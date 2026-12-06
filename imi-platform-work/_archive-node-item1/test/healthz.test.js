// GET /healthz: the program's "am I alive, and can I reach my database" answer.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { startServer } from '../src/server.js';
import { loadConfig } from '../src/config.js';
import { createPool } from '../src/db.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));

// Port 0 = the system picks a free port, so the tests never fight over one.
const envWith = (extra = {}) => ({ ...process.env, IMI_HTTP_PORT: '0', ...extra });

async function withServer(env, fn) {
  const config = loadConfig(env);
  const pool = createPool(config);
  const server = await startServer(config, pool);
  const { address, port } = server.address();
  try {
    await fn({ base: `http://${address}:${port}`, server });
  } finally {
    await new Promise((r) => server.close(r));
    await pool.end();
  }
}

test('GET /healthz answers ok and db true when the database is up', async () => {
  await withServer(envWith(), async ({ base }) => {
    const res = await fetch(`${base}/healthz`);
    assert.equal(res.status, 200);
    assert.match(res.headers.get('content-type'), /^application\/json/);
    assert.equal(res.headers.get('cache-control'), 'no-store');
    const body = await res.json();
    assert.deepEqual(Object.keys(body).sort(), ['db', 'ok', 'time', 'version']);
    assert.equal(body.ok, true);
    assert.equal(body.db, true);
    assert.equal(body.version, pkg.version);
    assert.ok(Math.abs(Date.now() - Date.parse(body.time)) < 10_000, 'time is now');
    assert.equal(new Date(body.time).toISOString(), body.time);
  });
});

test('with the database unreachable it answers 503, ok false, db false, and leaks no error text', async () => {
  // port 1: nothing listens there
  await withServer(envWith({ IMI_DB_PORT: '1' }), async ({ base }) => {
    const res = await fetch(`${base}/healthz`);
    assert.equal(res.status, 503);
    const body = await res.json();
    assert.deepEqual(Object.keys(body).sort(), ['db', 'ok', 'time', 'version']);
    assert.equal(body.ok, false);
    assert.equal(body.db, false);
  });
});

test('with a wrong database password it answers 503 and db false', async () => {
  await withServer(envWith({ IMI_DB_PASSWORD: 'definitely-wrong' }), async ({ base }) => {
    const res = await fetch(`${base}/healthz`);
    assert.equal(res.status, 503);
    const body = await res.json();
    assert.equal(body.ok, false);
    assert.equal(body.db, false);
    assert.ok(!JSON.stringify(body).includes('definitely-wrong'));
  });
});

test('other paths are 404, other methods are 405, and both answer JSON', async () => {
  await withServer(envWith(), async ({ base }) => {
    for (const path of ['/', '/healthz/', '/nope', '/healthz/../x']) {
      const res = await fetch(`${base}${path}`);
      assert.equal(res.status, 404, path);
      assert.deepEqual(await res.json(), { error: 'not_found' });
    }
    const post = await fetch(`${base}/healthz`, { method: 'POST', body: '{}' });
    assert.equal(post.status, 405);
    assert.equal(post.headers.get('allow'), 'GET');
    assert.deepEqual(await post.json(), { error: 'method_not_allowed' });
    const withQuery = await fetch(`${base}/healthz?x=1`);
    assert.equal(withQuery.status, 200);
  });
});

test('the server listens on 127.0.0.1 only', async () => {
  await withServer(envWith(), async ({ server }) => {
    assert.equal(server.address().address, '127.0.0.1');
  });
});

test('npm start (src/index.js) runs for real: listens, answers /healthz, stops cleanly on SIGTERM', async () => {
  const envFile = process.env.IMI_ENV_FILE || join(homedir(), 'imi-dev', '.env');
  const child = spawn(process.execPath, [`--env-file=${envFile}`, join(root, 'src', 'index.js')], {
    env: { ...process.env, IMI_HTTP_PORT: '0' },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let out = '';
  let err = '';
  child.stdout.on('data', (d) => (out += d));
  child.stderr.on('data', (d) => (err += d));
  const exited = new Promise((resolve) => child.once('exit', (code, signal) => resolve({ code, signal })));
  try {
    const url = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`no listening line; stdout=${out} stderr=${err}`)), 8000);
      const check = () => {
        const m = out.match(/listening on (http:\/\/127\.0\.0\.1:\d+)/);
        if (m) { clearTimeout(timer); resolve(m[1]); }
      };
      child.stdout.on('data', check);
      check();
    });
    const body = await (await fetch(`${url}/healthz`)).json();
    assert.equal(body.ok, true);
    assert.equal(body.db, true);
  } finally {
    child.kill('SIGTERM');
  }
  const { code } = await exited;
  assert.equal(code, 0, `expected a clean stop; stderr=${err}`);
  assert.ok(!/password/i.test(out + err), 'nothing printed mentions the password');
});

// The repository holds source files only: no node_modules, no secrets, no databases, no dumps.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { readFileSync, statSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');

function git(...args) {
  return execFileSync('git', args, { cwd: root, encoding: 'utf8' });
}
function isIgnored(path) {
  // --no-index: judge by the patterns alone, even for a file that is already tracked.
  return spawnSync('git', ['check-ignore', '-q', '--no-index', path], { cwd: root }).status === 0;
}

test('.gitignore keeps libraries, secrets, databases, dumps and bundles out', () => {
  const mustIgnore = [
    'node_modules/pg/index.js', '.venv/bin/python', 'backend/core/__pycache__/views.cpython-314.pyc', 'frontend/.next/build.js', '.env', '.env.local', '.env.production',
    'server.pem', 'server.key', 'pgdata/PG_VERSION', 'backup.dump', 'imi.backup', 'x.sqlc',
    'x.pgdump', 'imi.sql.gz', '_bundles/imi-platform-1.bundle', 'x.bundle', '.DS_Store',
  ];
  for (const p of mustIgnore) assert.ok(isIgnored(p), `${p} must be ignored`);
});

test('.gitignore does NOT hide the files that must be tracked', () => {
  const mustTrack = [
    'backend/requirements.txt', '.env.example', 'backend/core/views.py', 'backend/manage.py', 'README.md', 'tasks.md', 'scripts/push-to-master.sh', '.gitignore',
  ];
  for (const p of mustTrack) assert.ok(!isIgnored(p), `${p} must not be ignored`);
});

function candidateFiles() {
  const tracked = git('ls-files', '-z').split('\0').filter(Boolean);
  const untracked = git('ls-files', '-z', '--others', '--exclude-standard').split('\0').filter(Boolean);
  return [...new Set([...tracked, ...untracked])].filter((f) => existsSync(join(root, f)));
}

test('no tracked or about-to-be-tracked file is a library, secret, database or dump', () => {
  const bad = /(^|\/)(node_modules|pgdata|_bundles)\/|(^|\/)\.env(\..+)?$|\.(pem|key|dump|backup|sqlc|pgdump|bundle)$|\.sql\.gz$/;
  const files = candidateFiles();
  assert.ok(files.length > 0);
  for (const f of files) {
    if (f === '.env.example') continue;
    assert.ok(!bad.test(f), `${f} must not be in the repository`);
  }
});

test('no file is large (this is source only)', () => {
  for (const f of candidateFiles()) {
    const size = statSync(join(root, f)).size;
    assert.ok(size <= 1_000_000, `${f} is ${size} bytes; the repository holds source files only`);
  }
});

test('no private key and no real database password appears in any repository file', () => {
  const pem = /-----BEGIN [A-Z ]*PRIVATE KEY-----/;
  let realPassword = null;
  const envFile = process.env.IMI_ENV_FILE || join(homedir(), 'imi-dev', '.env');
  if (existsSync(envFile)) {
    const m = readFileSync(envFile, 'utf8').match(/^IMI_DB_PASSWORD=(.+)$/m);
    if (m && m[1].length >= 12) realPassword = m[1].trim();
  }
  for (const f of candidateFiles()) {
    const text = readFileSync(join(root, f), 'utf8');
    assert.ok(!pem.test(text), `${f} holds a private key`);
    // The message never prints the password itself.
    if (realPassword) assert.ok(!text.includes(realPassword), `${f} contains the database password from the private settings file`);
  }
});

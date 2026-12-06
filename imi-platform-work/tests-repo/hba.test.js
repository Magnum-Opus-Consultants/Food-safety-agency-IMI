// Who may reach the IMI dev database, from where. Reads the settings text (template, and the live files when the
// cluster exists) and, when the server is up, tries the machine's own network address from the outside.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { homedir, networkInterfaces, userInfo } from 'node:os';
import { connect } from 'node:net';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const devHome = process.env.IMI_DEV_HOME || join(homedir(), 'imi-dev');
const pgdata = join(devHome, 'pgdata');

function hbaRules(text) {
  return text.split('\n').map((l) => l.replace(/#.*/, '').trim()).filter(Boolean).map((l) => l.split(/\s+/));
}
function effectiveConf(text) {
  const conf = {};
  for (const line of text.split('\n')) {
    const m = line.replace(/#.*/, '').trim().match(/^([a-z_.]+)\s*=\s*(.+)$/);
    if (m) conf[m[1]] = m[2].trim().replace(/^'(.*)'$/, '$1'); // the last one wins
  }
  return conf;
}

function checkHba(text, osUser) {
  const rules = hbaRules(text);
  assert.ok(rules.length >= 2, 'expected at least the two access lines');
  for (const r of rules) {
    const [type, db, user, ...rest] = r;
    const method = rest[rest.length - 1];
    assert.ok(['local', 'host'].includes(type), `only local and host lines are allowed, found: ${type}`);
    assert.notEqual(method, 'trust', 'no trust line anywhere');
    assert.ok(['peer', 'scram-sha-256'].includes(method), `method ${method} is not allowed`);
    assert.notEqual(db, 'replication');
    if (type === 'host') {
      assert.equal(rest.length, 2, 'a host line is: address method');
      assert.equal(rest[0], '127.0.0.1/32', 'a host line allows 127.0.0.1/32 only');
      // The dev database, Django's throw-away test copy and the maintenance database Django needs to make and drop it; nothing else.
      // scripts/mac-demo.sh adds ONE more name, imi_demo (the Schedule 9 demonstration database), to the live file only; the template never has it.
      assert.ok(['imi_dev,test_imi_dev,postgres', 'imi_dev,test_imi_dev,postgres,imi_demo'].includes(db), `unexpected database list: ${db}`);
      assert.equal(user, 'imi_dev');
      assert.equal(method, 'scram-sha-256');
    } else {
      assert.equal(user, osUser, 'the private socket is for the Mac user only');
      assert.equal(method, 'peer');
    }
  }
  assert.ok(rules.some((r) => r[0] === 'host'), 'the imi_dev role needs its one host line');
  for (const bad of ['0.0.0.0', '::/0', 'samehost', 'samenet', '/0']) assert.ok(!text.replace(/#.*/g, '').includes(bad), `${bad} must not appear`);
}

test('pg_hba template: password for imi_dev from 127.0.0.1 only, no trust anywhere', () => {
  const t = readFileSync(join(root, 'db', 'pg_hba.conf.template'), 'utf8').replace(/@OSUSER@/g, 'macuser');
  checkHba(t, 'macuser');
});

test('postgresql.conf template: listens on 127.0.0.1 only, port 5434, private socket folder', () => {
  const c = effectiveConf(readFileSync(join(root, 'db', 'postgresql.conf.template'), 'utf8'));
  assert.equal(c.listen_addresses, '127.0.0.1');
  assert.equal(c.port, '5434');
  assert.match(c.unix_socket_directories, /^@RUN_DIR@$/);
  assert.equal(c.unix_socket_permissions, '0700');
  assert.equal(c.password_encryption, 'scram-sha-256');
});

test('the live pg_hba.conf and postgresql.conf match (cluster exists on this machine)', (t) => {
  if (!existsSync(join(pgdata, 'pg_hba.conf'))) { t.skip(`no cluster at ${pgdata} on this machine; the template tests above still ran`); return; }
  checkHba(readFileSync(join(pgdata, 'pg_hba.conf'), 'utf8'), userInfo().username);
  const c = effectiveConf(readFileSync(join(pgdata, 'postgresql.conf'), 'utf8'));
  assert.equal(c.listen_addresses, '127.0.0.1');
  assert.equal(c.port, '5434');
  assert.notEqual(c.port, '5432');
  assert.equal(c.unix_socket_directories, join(devHome, 'run'));
  assert.equal(c.unix_socket_permissions, '0700');
  assert.ok(!existsSync(join(pgdata, 'postmaster.opts')) || !/ -p 5432/.test(readFileSync(join(pgdata, 'postmaster.opts'), 'utf8')));
});

test('the private settings file is mode 600', (t) => {
  const f = join(devHome, '.env');
  if (!existsSync(f)) { t.skip(`no ${f} on this machine`); return; }
  assert.equal((statSync(f).mode & 0o777).toString(8), '600');
  assert.equal((statSync(devHome).mode & 0o777).toString(8), '700');
});

function tryConnect(host, port) {
  return new Promise((resolve) => {
    const s = connect({ host, port, timeout: 1500 });
    s.once('connect', () => { s.destroy(); resolve('connected'); });
    s.once('timeout', () => { s.destroy(); resolve('timeout'); });
    s.once('error', (e) => resolve(e.code || 'error'));
  });
}

test('from outside localhost the database port is not reachable (the Mac\'s own network address is refused)', async (t) => {
  assert.equal(await tryConnect('127.0.0.1', 5434), 'connected', 'the dev database must be running (sh scripts/db-start.sh)');
  const lan = Object.values(networkInterfaces()).flat().find((i) => i && i.family === 'IPv4' && !i.internal);
  if (!lan) { t.skip('this machine has no non-loopback IPv4 address to try'); return; }
  assert.notEqual(await tryConnect(lan.address, 5434), 'connected', 'the database answered on the network address');
  assert.notEqual(await tryConnect('::1', 5434), 'connected', 'the database answered on ::1');
});

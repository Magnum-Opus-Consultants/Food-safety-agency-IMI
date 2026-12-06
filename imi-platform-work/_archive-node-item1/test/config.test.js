import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig, ConfigError } from '../src/config.js';

const SECRET = 'not-a-real-password-for-tests';
const good = () => ({
  IMI_DB_HOST: '127.0.0.1', IMI_DB_PORT: '5434', IMI_DB_NAME: 'imi_dev', IMI_DB_USER: 'imi_dev',
  IMI_DB_PASSWORD: SECRET, IMI_HTTP_PORT: '3470',
});

test('a complete environment loads; the web address defaults to 127.0.0.1', () => {
  const c = loadConfig(good());
  assert.equal(c.db.port, 5434);
  assert.equal(c.db.database, 'imi_dev');
  assert.equal(c.http.host, '127.0.0.1');
  assert.equal(c.http.port, 3470);
  assert.equal(c.db.password, SECRET);
});

test('the password never shows when the settings are printed or turned into JSON', () => {
  const c = loadConfig(good());
  assert.ok(!JSON.stringify(c).includes(SECRET));
  assert.ok(!Object.keys(c.db).includes('password'));
});

test('a missing setting is refused by name, and the message never contains the password', () => {
  for (const key of Object.keys(good())) {
    const env = good();
    delete env[key];
    assert.throws(() => loadConfig(env), (e) => e instanceof ConfigError && e.message.includes(key) && !e.message.includes(SECRET));
  }
});

test('port 5432 (Meat Factor X) is refused for the database', () => {
  assert.throws(() => loadConfig({ ...good(), IMI_DB_PORT: '5432' }), /5432/);
});

test('a database host or web address that is not this machine is refused', () => {
  assert.throws(() => loadConfig({ ...good(), IMI_DB_HOST: '10.0.0.5' }), ConfigError);
  assert.throws(() => loadConfig({ ...good(), IMI_DB_HOST: 'db.example.com' }), ConfigError);
  assert.throws(() => loadConfig({ ...good(), IMI_HTTP_HOST: '0.0.0.0' }), ConfigError);
  assert.throws(() => loadConfig({ ...good(), IMI_HTTP_HOST: '192.168.1.20' }), ConfigError);
});

test('a bad port number is refused', () => {
  for (const bad of ['abc', '-1', '70000', '12.5', ' ']) {
    assert.throws(() => loadConfig({ ...good(), IMI_DB_PORT: bad }), ConfigError, bad);
  }
  assert.throws(() => loadConfig({ ...good(), IMI_HTTP_PORT: '99999' }), ConfigError);
});

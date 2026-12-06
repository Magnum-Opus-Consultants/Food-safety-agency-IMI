// The migration runner. Each test works in its own scratch schema inside imi_dev (own scratch, dropped afterwards),
// so the real schema_migrations of imi_dev is never touched. Needs the dev database running.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes, createHash } from 'node:crypto';
import { mkdtemp, writeFile, copyFile, readFile, rename } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from '../src/config.js';
import { createClient } from '../src/db.js';
import { migrate, MigrationError, readMigrationFiles } from '../src/migrate.js';

const REAL_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'migrations');
const config = loadConfig();

async function newClient(schema) {
  const c = createClient(config);
  await c.connect();
  await c.query(`SET search_path TO ${schema}`);
  return c;
}

async function withScratch(fn) {
  const schema = `scratch_${randomBytes(6).toString('hex')}`;
  const admin = createClient(config);
  await admin.connect();
  await admin.query(`CREATE SCHEMA ${schema}`);
  const client = await newClient(schema);
  const dir = await mkdtemp(join(tmpdir(), 'imi-mig-'));
  try {
    await fn({ client, dir, schema, admin });
  } finally {
    await client.end();
    await admin.query(`DROP SCHEMA ${schema} CASCADE`);
    await admin.end();
  }
}

async function seedDir(dir, extra = {}) {
  await copyFile(join(REAL_DIR, '0001_schema_migrations.sql'), join(dir, '0001_schema_migrations.sql'));
  for (const [name, sql] of Object.entries(extra)) await writeFile(join(dir, name), sql);
}

async function rejects(promise, code) {
  await assert.rejects(promise, (e) => e instanceof MigrationError && e.code === code, `expected MigrationError ${code}`);
}

test('the real migrations/ folder applies once, records its fingerprint, and a second run does nothing', async () => {
  await withScratch(async ({ client }) => {
    const first = await migrate(client, REAL_DIR);
    assert.deepEqual(first.applied, ['0001_schema_migrations.sql']);
    const rows = (await client.query('SELECT version, name, checksum FROM schema_migrations')).rows;
    assert.equal(rows.length, 1);
    assert.equal(rows[0].version, 1);
    const bytes = await readFile(join(REAL_DIR, '0001_schema_migrations.sql'));
    assert.equal(rows[0].checksum, createHash('sha256').update(bytes).digest('hex'));
    const second = await migrate(client, REAL_DIR);
    assert.deepEqual(second.applied, []);
  });
});

test('a changed applied migration is refused, and nothing is changed', async () => {
  await withScratch(async ({ client, dir }) => {
    await seedDir(dir, { '0002_first_table.sql': 'CREATE TABLE t1 (a integer);\n' });
    assert.equal((await migrate(client, dir)).applied.length, 2);
    // someone edits an applied migration
    await writeFile(join(dir, '0002_first_table.sql'), 'CREATE TABLE t1 (a integer, b integer);\n');
    await rejects(migrate(client, dir), 'CHECKSUM_MISMATCH');
    const cols = (await client.query(`SELECT column_name FROM information_schema.columns WHERE table_name = 't1' AND table_schema = current_schema()`)).rows;
    assert.deepEqual(cols.map((c) => c.column_name), ['a']); // the table was not touched
    // even adding one blank line to an applied migration counts as a change
    await writeFile(join(dir, '0002_first_table.sql'), 'CREATE TABLE t1 (a integer);\n\n');
    await rejects(migrate(client, dir), 'CHECKSUM_MISMATCH');
    // a pending migration is NOT applied while the history is wrong
    await writeFile(join(dir, '0003_more.sql'), 'CREATE TABLE t2 (a integer);\n');
    await rejects(migrate(client, dir), 'CHECKSUM_MISMATCH');
    const t2 = (await client.query(`SELECT to_regclass('t2') AS t`)).rows[0].t;
    assert.equal(t2, null);
  });
});

test('an applied migration whose file is gone, or renamed, is refused', async () => {
  await withScratch(async ({ client, dir }) => {
    await seedDir(dir, { '0002_x.sql': 'CREATE TABLE t1 (a integer);\n' });
    await migrate(client, dir);
    await rename(join(dir, '0002_x.sql'), join(dir, '0002_y.sql'));
    await rejects(migrate(client, dir), 'CHANGED');
    await rename(join(dir, '0002_y.sql'), join(dir, '0002_x.sql'));
    const onlyFirst = await mkdtemp(join(tmpdir(), 'imi-mig-'));
    await seedDir(onlyFirst);
    await rejects(migrate(client, onlyFirst), 'MISSING_FILE');
  });
});

test('a new migration applies after the old ones; a failing one is rolled back completely and can be fixed', async () => {
  await withScratch(async ({ client, dir }) => {
    await seedDir(dir);
    await migrate(client, dir);
    await writeFile(join(dir, '0002_bad.sql'), 'CREATE TABLE half_done (a integer);\nINSERT INTO no_such_table VALUES (1);\n');
    await rejects(migrate(client, dir), 'FAILED');
    assert.equal((await client.query(`SELECT to_regclass('half_done') AS t`)).rows[0].t, null, 'the half-done table must not exist');
    assert.equal((await client.query('SELECT count(*)::int AS n FROM schema_migrations')).rows[0].n, 1);
    // it was never applied, so fixing the file is allowed
    await writeFile(join(dir, '0002_bad.sql'), 'CREATE TABLE done_now (a integer);\n');
    assert.deepEqual((await migrate(client, dir)).applied, ['0002_bad.sql']);
  });
});

test('badly named, duplicated, gapped, empty or transaction-wrapped files are refused before anything runs', async () => {
  const cases = [
    ['BAD_NAME', { 'oops.sql': 'SELECT 1;' }],
    ['BAD_NAME', { '0002-Wrong.sql': 'SELECT 1;' }],
    ['DUPLICATE_VERSION', { '0002_a.sql': 'SELECT 1;', '0002_b.sql': 'SELECT 1;' }],
    ['GAP', { '0003_skips_two.sql': 'SELECT 1;' }],
    ['BAD_CONTENT', { '0002_empty.sql': '  \n' }],
    ['BAD_CONTENT', { '0002_tx.sql': 'BEGIN;\nCREATE TABLE z (a integer);\nCOMMIT;\n' }],
  ];
  for (const [code, extra] of cases) {
    await withScratch(async ({ client, dir }) => {
      await seedDir(dir, extra);
      await rejects(migrate(client, dir), code);
      assert.equal((await client.query(`SELECT to_regclass('schema_migrations') AS t`)).rows[0].t, null, 'nothing may have run');
    });
  }
});

test('a function body with a bare BEGIN and END; is accepted (the transaction check only refuses real transaction statements)', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'imi-mig-'));
  await seedDir(dir, { '0002_fn.sql': 'CREATE FUNCTION f() RETURNS integer LANGUAGE plpgsql AS $$\nBEGIN\n  RETURN 1;\nEND;\n$$;\n' });
  assert.equal((await readMigrationFiles(dir)).length, 2);
});

test('two runners at once: one applies, the other waits and finds nothing left to do', async () => {
  await withScratch(async ({ client, dir, schema }) => {
    await seedDir(dir, { '0002_a.sql': 'CREATE TABLE ta (a integer);\n', '0003_b.sql': 'CREATE TABLE tb (a integer);\n' });
    const other = await newClient(schema);
    try {
      const [r1, r2] = await Promise.all([migrate(client, dir), migrate(other, dir)]);
      assert.equal(r1.applied.length + r2.applied.length, 3);
      assert.equal((await client.query('SELECT count(*)::int AS n FROM schema_migrations')).rows[0].n, 3);
    } finally {
      await other.end();
    }
  });
});

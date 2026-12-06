// A tiny migration runner. migrations/ holds numbered files 0001_name.sql, 0002_name.sql, ...
// Each runs once, in order, in its own transaction, and is recorded in schema_migrations with a
// fingerprint (SHA-256) of the file. A migration that was already applied is NEVER edited: if its file
// differs from the recorded fingerprint, if it was renamed, or if it is missing, the runner refuses and
// changes nothing. To change the database, add a new numbered file.
import { createHash } from 'node:crypto';
import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';

export class MigrationError extends Error {
  constructor(code, message, options) {
    super(message, options);
    this.name = 'MigrationError';
    this.code = code;
  }
}

const NAME_RE = /^(\d{4})_([a-z0-9]+(?:_[a-z0-9]+)*)\.sql$/;
// A line that is just BEGIN; / COMMIT; / ROLLBACK; / START TRANSACTION; (function bodies with a bare BEGIN or END; are fine).
const TRANSACTION_WORDS = /^\s*(begin|start\s+transaction|commit|rollback)\s*(work|transaction)?\s*;/im;
const LOCK_KEY = 7_340_001; // arbitrary number: one runner at a time on one database

const sha256 = (buf) => createHash('sha256').update(buf).digest('hex');

export async function readMigrationFiles(dir) {
  const names = (await readdir(dir)).filter((n) => !n.startsWith('.')).sort();
  const files = [];
  for (const name of names) {
    const m = NAME_RE.exec(name);
    if (!m) throw new MigrationError('BAD_NAME', `migration file "${name}" must be named like 0001_short_name.sql`);
    const version = Number(m[1]);
    if (files.some((f) => f.version === version)) throw new MigrationError('DUPLICATE_VERSION', `two migration files share number ${m[1]}`);
    const bytes = await readFile(join(dir, name));
    const text = bytes.toString('utf8');
    if (text.trim() === '') throw new MigrationError('BAD_CONTENT', `migration ${name} is empty`);
    if (TRANSACTION_WORDS.test(text)) {
      throw new MigrationError('BAD_CONTENT', `migration ${name} contains a transaction statement; the runner wraps each file in its own transaction`);
    }
    files.push({ version, name, sql: text, checksum: sha256(bytes) });
  }
  files.sort((a, b) => a.version - b.version);
  files.forEach((f, i) => {
    if (f.version !== i + 1) throw new MigrationError('GAP', `migration numbers must run 1, 2, 3 ... without gaps; expected ${String(i + 1).padStart(4, '0')} but found ${f.name}`);
  });
  return files;
}

async function loadApplied(client) {
  const t = await client.query(`SELECT to_regclass('schema_migrations') AS t`);
  if (t.rows[0].t === null) return [];
  const r = await client.query('SELECT version, name, checksum FROM schema_migrations ORDER BY version');
  return r.rows;
}

// Applies every pending migration. `client` is a connected pg client; its search_path decides where
// schema_migrations lives. Returns { applied: [file names newly applied], total }.
export async function migrate(client, dir, { log = () => {} } = {}) {
  const files = await readMigrationFiles(dir);
  await client.query('SELECT pg_advisory_lock($1)', [LOCK_KEY]);
  try {
    const applied = await loadApplied(client);

    applied.forEach((row, i) => {
      if (row.version !== i + 1) throw new MigrationError('HISTORY_GAP', `the database records migration ${row.version} but not ${i + 1}; its history is not in order`);
    });
    for (const row of applied) {
      const file = files[row.version - 1];
      if (!file) throw new MigrationError('MISSING_FILE', `migration ${row.name} was applied but its file is gone`);
      if (file.name !== row.name) throw new MigrationError('CHANGED', `migration ${row.version} was applied as ${row.name} but the file is now called ${file.name}`);
      if (file.checksum !== row.checksum) {
        throw new MigrationError('CHECKSUM_MISMATCH',
          `migration ${row.name} was changed after it was applied (recorded ${row.checksum.slice(0, 12)}, file now ${file.checksum.slice(0, 12)}). ` +
          'Applied migrations are never edited; add a new numbered migration instead. Nothing was changed.');
      }
    }

    const done = [];
    for (const file of files.slice(applied.length)) {
      try {
        await client.query('BEGIN');
        await client.query(file.sql);
        await client.query('INSERT INTO schema_migrations (version, name, checksum) VALUES ($1, $2, $3)', [file.version, file.name, file.checksum]);
        await client.query('COMMIT');
      } catch (err) {
        await client.query('ROLLBACK').catch(() => {});
        throw new MigrationError('FAILED', `migration ${file.name} failed and was rolled back: ${err.message}`, { cause: err });
      }
      log(`applied ${file.name}`);
      done.push(file.name);
    }
    return { applied: done, total: files.length };
  } finally {
    await client.query('SELECT pg_advisory_unlock($1)', [LOCK_KEY]).catch(() => {});
  }
}

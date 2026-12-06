// Usage: npm run migrate   (settings come from ~/imi-dev/.env through scripts/run-node.sh)
import { loadConfig } from '../src/config.js';
import { createClient } from '../src/db.js';
import { migrate, MigrationError } from '../src/migrate.js';

const dir = new URL('../migrations/', import.meta.url).pathname;
const client = createClient(loadConfig());
try {
  await client.connect();
  const r = await migrate(client, dir, { log: (m) => console.log(`migrate: ${m}`) });
  console.log(`migrate: done. ${r.applied.length} applied now, ${r.total} migration files in total.`);
} catch (err) {
  console.error(`migrate: STOPPED (${err instanceof MigrationError ? err.code : err.name}): ${err.message}`);
  process.exitCode = err instanceof MigrationError ? 1 : 2;
} finally {
  await client.end().catch(() => {});
}

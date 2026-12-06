// Entry point: npm start. Settings come from the environment (see scripts/run-node.sh).
import { loadConfig } from './config.js';
import { createPool } from './db.js';
import { startServer, VERSION } from './server.js';

let pool;
let server;
try {
  const config = loadConfig();
  pool = createPool(config);
  server = await startServer(config, pool);
} catch (err) {
  console.error(`imi-platform: could not start: ${err.message}`);
  process.exit(1);
}

const { address, port } = server.address();
console.log(`imi-platform ${VERSION} listening on http://${address}:${port}`);

let stopping = false;
async function stop() {
  if (stopping) return;
  stopping = true;
  server.close();
  server.closeAllConnections();
  await pool.end().catch(() => {});
  process.exit(0);
}
process.on('SIGINT', stop);
process.on('SIGTERM', stop);

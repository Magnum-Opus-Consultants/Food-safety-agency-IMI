// The IMI program's web server (Node's own http module). Item 1 serves one thing: GET /healthz.
import { createServer as createHttpServer } from 'node:http';
import { readFileSync } from 'node:fs';

export const VERSION = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version;
const DB_CHECK_MS = 2000;

function sendJson(res, status, body, headers = {}) {
  const text = JSON.stringify(body);
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': Buffer.byteLength(text),
    'cache-control': 'no-store',
    'x-content-type-options': 'nosniff',
    ...headers,
  });
  res.end(text);
}

// True only if the database answers a trivial question within a couple of seconds.
async function databaseIsUp(pool) {
  let timer;
  try {
    const query = pool.query('SELECT 1');
    query.catch(() => {}); // if the timer wins, a late failure must not become an unhandled error
    await Promise.race([
      query,
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('timeout')), DB_CHECK_MS); }),
    ]);
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

export function createServer({ pool }) {
  return createHttpServer(async (req, res) => {
    try {
      req.resume(); // slice 1 reads no request bodies
      const path = new URL(req.url, 'http://localhost').pathname;
      if (path !== '/healthz') return sendJson(res, 404, { error: 'not_found' });
      if (req.method !== 'GET') return sendJson(res, 405, { error: 'method_not_allowed' }, { allow: 'GET' });
      const db = await databaseIsUp(pool);
      return sendJson(res, db ? 200 : 503, { ok: db, db, version: VERSION, time: new Date().toISOString() });
    } catch (err) {
      console.error(`request failed: ${err.name}`);
      if (!res.headersSent) sendJson(res, 500, { error: 'internal' });
      else res.destroy();
    }
  });
}

// Listens on the configured loopback address (config.js has already refused anything else).
export function startServer(config, pool) {
  const server = createServer({ pool });
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(config.http.port, config.http.host, () => {
      server.off('error', reject);
      resolve(server);
    });
  });
}

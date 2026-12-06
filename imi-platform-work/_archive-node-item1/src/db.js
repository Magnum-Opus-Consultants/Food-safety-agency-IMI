import pg from 'pg';

export function clientSettings(config) {
  const { host, port, database, user, password } = config.db;
  return { host, port, database, user, password, application_name: 'imi-platform' };
}

export function createPool(config) {
  const pool = new pg.Pool({
    ...clientSettings(config),
    max: 5,
    connectionTimeoutMillis: 2000,
    idleTimeoutMillis: 10_000,
  });
  // An idle connection that drops must not crash the program; the next query will reconnect.
  pool.on('error', () => {});
  return pool;
}

export function createClient(config) {
  return new pg.Client(clientSettings(config));
}

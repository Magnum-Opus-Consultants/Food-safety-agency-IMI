// Settings come from the environment (in practice ~/imi-dev/.env), never from the code.
// The program talks only to this Mac: the database host and the web address must be loopback,
// and the database port may never be 5432 (that is Meat Factor X's server).

export class ConfigError extends Error {
  constructor(message) {
    super(message);
    this.name = 'ConfigError';
  }
}

const LOOPBACK = new Set(['127.0.0.1', '::1', 'localhost']);
const MFX_DB_PORT = 5432;

export function loadConfig(env = process.env) {
  const need = (key) => {
    const v = env[key];
    if (v === undefined || v === '') throw new ConfigError(`missing setting ${key}`);
    return v;
  };
  const portOf = (key, { allowZero = false } = {}) => {
    const raw = need(key);
    const n = Number(raw);
    if (!/^\d+$/.test(raw) || !Number.isInteger(n) || n > 65535 || n < (allowZero ? 0 : 1)) {
      throw new ConfigError(`setting ${key} must be a port number`);
    }
    return n;
  };

  const dbHost = need('IMI_DB_HOST');
  if (!LOOPBACK.has(dbHost)) throw new ConfigError('IMI_DB_HOST must be this machine (127.0.0.1)');
  const dbPort = portOf('IMI_DB_PORT');
  if (dbPort === MFX_DB_PORT) throw new ConfigError('IMI_DB_PORT must not be 5432: that is Meat Factor X\'s database');

  const httpHost = env.IMI_HTTP_HOST === undefined || env.IMI_HTTP_HOST === '' ? '127.0.0.1' : env.IMI_HTTP_HOST;
  if (!LOOPBACK.has(httpHost)) throw new ConfigError('IMI_HTTP_HOST must be this machine (127.0.0.1)');

  const db = { host: dbHost, port: dbPort, database: need('IMI_DB_NAME'), user: need('IMI_DB_USER') };
  // Not enumerable: printing or JSON-ing the settings never shows the password.
  Object.defineProperty(db, 'password', { value: need('IMI_DB_PASSWORD'), enumerable: false });

  return Object.freeze({
    db: Object.freeze(db),
    http: Object.freeze({ host: httpHost, port: portOf('IMI_HTTP_PORT', { allowZero: true }) }),
  });
}

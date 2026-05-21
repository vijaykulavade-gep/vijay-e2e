import sql from 'mssql';
import { config } from '../config/config';
import { logger } from '../utils/logger';

let pool: sql.ConnectionPool | null = null;
let connectingPromise: Promise<sql.ConnectionPool> | null = null;

function parseDatabaseUrl(url: string): sql.config {
  const parsed = new URL(url);
  return {
    user: decodeURIComponent(parsed.username),
    password: decodeURIComponent(parsed.password),
    server: parsed.hostname,
    port: parsed.port ? parseInt(parsed.port, 10) : 1433,
    database: parsed.pathname.replace(/^\//, ''),
    options: {
      encrypt: true,
      trustServerCertificate: config.nodeEnv !== 'production',
    },
    pool: {
      max: config.maxConnections,
      min: 0,
      idleTimeoutMillis: 30000,
    },
    requestTimeout: config.requestTimeout * 1000,
  };
}

export async function getPool(): Promise<sql.ConnectionPool> {
  if (pool?.connected) {
    return pool;
  }

  if (connectingPromise) {
    return connectingPromise;
  }

  connectingPromise = (async () => {
    const sqlConfig = parseDatabaseUrl(config.databaseUrl);
    const newPool = new sql.ConnectionPool(sqlConfig);

    newPool.on('error', (err: Error) => {
      logger.error({ err }, 'Database connection pool error');
      pool = null;
      connectingPromise = null;
    });

    await newPool.connect();
    pool = newPool;
    connectingPromise = null;
    logger.info('Database connection pool established');
    return pool;
  })();

  return connectingPromise;
}

export async function closePool(): Promise<void> {
  if (pool) {
    await pool.close();
    pool = null;
    connectingPromise = null;
    logger.info('Database connection pool closed');
  }
}

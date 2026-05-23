import 'dotenv/config';
import { config } from './config/config';
import { createApp } from './app';
import { logger } from './utils/logger';
import { closePool } from './database/connection';

const app = createApp();

const server = app.listen(config.port, () => {
  logger.info({ action: 'server_start', port: config.port, env: config.nodeEnv }, 'Server listening');
});

let shuttingDown = false;

async function shutdown(signal: string): Promise<void> {
  if (shuttingDown) return;
  shuttingDown = true;

  logger.info({ action: 'shutdown_start', signal }, 'Graceful shutdown initiated');

  const forceExit = setTimeout(() => {
    logger.error({ action: 'shutdown_timeout' }, 'Graceful shutdown timed out — forcing exit');
    process.exit(1);
  }, 30_000);
  forceExit.unref();

  server.close(async () => {
    try {
      await closePool();
      logger.info({ action: 'shutdown_complete' }, 'Shutdown complete');
    } catch (err) {
      logger.error({ action: 'shutdown_error', err }, 'Error closing DB pool during shutdown');
    } finally {
      clearTimeout(forceExit);
      process.exit(0);
    }
  });
}

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));

export { app };

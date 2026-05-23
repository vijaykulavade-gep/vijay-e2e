import { Request, Response } from 'express';
import { getPool } from '../database/connection';

export function live(_req: Request, res: Response): void {
  res.json({ status: 'alive', timestamp: new Date().toISOString() });
}

export async function ready(_req: Request, res: Response): Promise<void> {
  const timestamp = new Date().toISOString();
  try {
    const pool = await getPool();
    await pool.request().query('SELECT 1 AS health_check');
    res.json({ status: 'ready', checks: { database: 'ok' }, timestamp });
  } catch (err) {
    res.status(503).json({
      status: 'not_ready',
      checks: { database: 'error' },
      errors: { database: err instanceof Error ? err.message : 'Connection failed' },
      timestamp,
    });
  }
}

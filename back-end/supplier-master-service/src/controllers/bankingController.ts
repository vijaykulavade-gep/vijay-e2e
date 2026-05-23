import { Request, Response, NextFunction } from 'express';
import * as bankingService from '../services/bankingService';
import { ValidationError } from '../utils/errors';

function meta(correlationId: string) {
  return { correlation_id: correlationId, timestamp: new Date().toISOString() };
}

function actor(req: Request): string {
  return req.user!.email || req.user!.sub;
}

export async function save(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const body = req.body as Record<string, string | undefined>;
    const { bank_name, account_number, routing_number, swift_code, currency } = body;

    if (!bank_name || !account_number || !routing_number || !currency) {
      throw new ValidationError('bank_name, account_number, routing_number, currency are required');
    }

    const banking = await bankingService.saveBankingInfo(
      req.params['id'],
      { bank_name, account_number, routing_number, swift_code, currency },
      actor(req),
      req.correlationId,
    );

    res.status(201).json({ data: banking, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function get(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const banking = await bankingService.getBankingInfo(req.params['id']);
    res.json({ data: banking, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

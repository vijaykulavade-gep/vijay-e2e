import { Request, Response, NextFunction } from 'express';
import * as categoryService from '../services/categoryService';
import { ValidationError } from '../utils/errors';

function meta(correlationId: string) {
  return { correlation_id: correlationId, timestamp: new Date().toISOString() };
}

function actor(req: Request): string {
  return req.user!.email || req.user!.sub;
}

export async function add(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const body = req.body as Record<string, unknown>;
    const { category_code, category_name, is_primary } = body;

    if (!category_code || typeof category_code !== 'string') {
      throw new ValidationError('category_code is required');
    }
    if (!category_name || typeof category_name !== 'string') {
      throw new ValidationError('category_name is required');
    }

    const category = await categoryService.addCategory(
      req.params['id'],
      { category_code, category_name, is_primary: Boolean(is_primary) },
      actor(req),
      req.correlationId,
    );

    res.status(201).json({ data: category, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function list(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const categories = await categoryService.getCategories(req.params['id']);
    res.json({ data: categories, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function remove(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    await categoryService.removeCategory(
      req.params['id'],
      req.params['mappingId'],
      actor(req),
      req.correlationId,
    );
    res.status(204).send();
  } catch (err) {
    next(err);
  }
}

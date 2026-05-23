import { Request, Response, NextFunction } from 'express';
import * as supplierService from '../services/supplierService';
import { UpdateSupplierInput } from '../models/supplierModel';
import { ValidationError } from '../utils/errors';

const VALID_STATUSES = ['PENDING', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'SUSPENDED'];

function meta(correlationId: string) {
  return { correlation_id: correlationId, timestamp: new Date().toISOString() };
}

function actor(req: Request): string {
  return req.user!.email || req.user!.sub;
}

export async function register(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const body = req.body as Record<string, string | undefined>;
    const { legal_name, trading_name, tax_id, country_of_registration,
            primary_contact_email, primary_contact_name, website_url } = body;

    if (!legal_name || !tax_id || !country_of_registration || !primary_contact_email || !primary_contact_name) {
      throw new ValidationError(
        'legal_name, tax_id, country_of_registration, primary_contact_email, primary_contact_name are required',
      );
    }

    const supplier = await supplierService.registerSupplier(
      { legal_name, trading_name, tax_id, country_of_registration,
        primary_contact_email, primary_contact_name, website_url },
      actor(req),
      req.correlationId,
    );

    res.status(201).json({
      data: {
        supplier_id: supplier.supplier_id,
        legal_name: supplier.legal_name,
        status: supplier.status,
        created_at: supplier.created_at,
      },
      meta: meta(req.correlationId),
    });
  } catch (err) {
    next(err);
  }
}

export async function list(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const q = req.query as Record<string, string | undefined>;
    const page = Math.max(1, parseInt(q['page'] ?? '1', 10) || 1);
    const page_size = Math.min(100, Math.max(1, parseInt(q['page_size'] ?? '20', 10) || 20));

    const result = await supplierService.listSuppliers({
      status: q['status'],
      category_code: q['category_code'],
      country: q['country'],
      page,
      page_size,
    });

    res.json({
      data: result.suppliers,
      pagination: {
        page,
        page_size,
        total_items: result.total,
        total_pages: Math.ceil(result.total / page_size),
      },
      meta: meta(req.correlationId),
    });
  } catch (err) {
    next(err);
  }
}

export async function getById(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const supplier = await supplierService.getSupplier(req.params['id']);
    res.json({ data: supplier, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function update(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const body = req.body as Record<string, string | undefined>;
    const input: UpdateSupplierInput = {
      trading_name: body['trading_name'],
      primary_contact_name: body['primary_contact_name'],
      website_url: body['website_url'],
    };

    const supplier = await supplierService.updateSupplier(
      req.params['id'],
      input,
      actor(req),
      req.correlationId,
    );

    res.json({
      data: {
        supplier_id: supplier.supplier_id,
        legal_name: supplier.legal_name,
        trading_name: supplier.trading_name,
        updated_at: supplier.updated_at,
      },
      meta: meta(req.correlationId),
    });
  } catch (err) {
    next(err);
  }
}

export async function updateStatus(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const { new_status } = req.body as { new_status?: string };

    if (!new_status) {
      throw new ValidationError('new_status is required');
    }
    if (!VALID_STATUSES.includes(new_status)) {
      throw new ValidationError(`new_status must be one of: ${VALID_STATUSES.join(', ')}`);
    }

    const supplier = await supplierService.transitionStatus(
      req.params['id'],
      new_status,
      actor(req),
      req.correlationId,
    );

    res.json({
      data: {
        supplier_id: supplier.supplier_id,
        status: supplier.status,
        transitioned_at: supplier.updated_at,
        transitioned_by: actor(req),
      },
      meta: meta(req.correlationId),
    });
  } catch (err) {
    next(err);
  }
}

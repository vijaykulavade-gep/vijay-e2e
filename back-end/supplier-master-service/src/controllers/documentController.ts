import { Request, Response, NextFunction } from 'express';
import * as documentService from '../services/documentService';
import { ValidationError } from '../utils/errors';

function meta(correlationId: string) {
  return { correlation_id: correlationId, timestamp: new Date().toISOString() };
}

function actor(req: Request): string {
  return req.user!.email || req.user!.sub;
}

export async function upload(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const body = req.body as Record<string, string | undefined>;
    const { document_type, document_url, expiry_date } = body;

    if (!document_type || !document_url) {
      throw new ValidationError('document_type and document_url are required');
    }
    if (!documentService.isValidDocumentType(document_type)) {
      throw new ValidationError(
        'document_type must be one of: TAX_CERT, INSURANCE, BANK_LETTER, ISO_CERT, FINANCIAL_STATEMENT',
      );
    }

    const document = await documentService.uploadDocument(
      req.params['id'],
      { document_type, document_url, expiry_date },
      actor(req),
      req.correlationId,
    );

    res.status(201).json({ data: document, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function list(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const documents = await documentService.getDocuments(req.params['id']);
    res.json({ data: documents, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

export async function verify(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const document = await documentService.verifyDocument(
      req.params['id'],
      req.params['docId'],
      actor(req),
      req.correlationId,
    );
    res.json({ data: document, meta: meta(req.correlationId) });
  } catch (err) {
    next(err);
  }
}

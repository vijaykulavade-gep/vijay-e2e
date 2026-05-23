import * as documentModel from '../models/documentModel';
import * as supplierModel from '../models/supplierModel';
import * as auditModel from '../models/auditModel';
import { DocumentRow } from '../models/documentModel';
import { AppError, NotFoundError, ForbiddenError } from '../utils/errors';
import { logger } from '../utils/logger';

export interface UploadDocumentInput {
  document_type: string;
  document_url: string;
  expiry_date?: string | null;
}

const VALID_DOCUMENT_TYPES = [
  'TAX_CERT',
  'INSURANCE',
  'BANK_LETTER',
  'ISO_CERT',
  'FINANCIAL_STATEMENT',
] as const;

export function isValidDocumentType(type: string): boolean {
  return (VALID_DOCUMENT_TYPES as readonly string[]).includes(type);
}

export async function uploadDocument(
  supplierId: string,
  input: UploadDocumentInput,
  performedBy: string,
  correlationId: string,
): Promise<DocumentRow> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  const document = await documentModel.createDocument({
    supplier_id: supplierId,
    document_type: input.document_type,
    document_url: input.document_url,
    expiry_date: input.expiry_date ?? null,
  });

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'DOCUMENT_UPLOADED',
    new_value: { document_id: document.document_id, document_type: document.document_type },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      document_id: document.document_id,
      document_type: document.document_type,
      action: 'DOCUMENT_UPLOADED',
      correlation_id: correlationId,
    },
    'Document uploaded',
  );

  return document;
}

export async function getDocuments(supplierId: string): Promise<DocumentRow[]> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');
  return documentModel.getDocumentsBySupplier(supplierId);
}

export async function verifyDocument(
  supplierId: string,
  documentId: string,
  performedBy: string,
  correlationId: string,
): Promise<DocumentRow> {
  const document = await documentModel.getDocumentById(documentId);
  if (!document) throw new NotFoundError('Document not found');

  if (document.supplier_id !== supplierId) {
    throw new ForbiddenError('UNAUTHORIZED_ACCESS', 'Document does not belong to this supplier');
  }

  // Idempotent: already verified documents are returned as-is
  if (document.is_verified) {
    return document;
  }

  const verified = await documentModel.verifyDocument(documentId, performedBy);
  if (!verified) {
    // Race condition: another request verified it between our check and update
    throw new AppError(409, 'DOCUMENT_ALREADY_VERIFIED', 'Document was already verified');
  }

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'DOCUMENT_VERIFIED',
    new_value: { document_id: documentId, verified_by: performedBy },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      document_id: documentId,
      action: 'DOCUMENT_VERIFIED',
      correlation_id: correlationId,
    },
    'Document verified',
  );

  return verified;
}

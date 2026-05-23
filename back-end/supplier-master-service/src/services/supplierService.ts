import * as supplierModel from '../models/supplierModel';
import * as auditModel from '../models/auditModel';
import { SupplierRow, UpdateSupplierInput, ListSuppliersOptions, ListSuppliersResult } from '../models/supplierModel';
import { AppError, NotFoundError, UnprocessableError } from '../utils/errors';
import { logger } from '../utils/logger';

export interface RegisterSupplierInput {
  legal_name: string;
  trading_name?: string | null;
  tax_id: string;
  country_of_registration: string;
  primary_contact_email: string;
  primary_contact_name: string;
  website_url?: string | null;
}

const ALLOWED_TRANSITIONS: Record<string, string[]> = {
  PENDING: ['UNDER_REVIEW'],
  UNDER_REVIEW: ['APPROVED', 'REJECTED', 'PENDING'],
  APPROVED: ['SUSPENDED'],
  SUSPENDED: ['APPROVED'],
  REJECTED: [],
};

export async function registerSupplier(
  input: RegisterSupplierInput,
  performedBy: string,
  correlationId: string,
): Promise<SupplierRow> {
  const [byTaxId, byEmail] = await Promise.all([
    supplierModel.getSupplierByTaxId(input.tax_id),
    supplierModel.getSupplierByEmail(input.primary_contact_email),
  ]);

  if (byTaxId) {
    throw new AppError(409, 'DUPLICATE_TAX_ID', 'A supplier with this tax ID already exists');
  }
  if (byEmail) {
    throw new AppError(409, 'DUPLICATE_EMAIL', 'A supplier with this email already exists');
  }

  const supplier = await supplierModel.createSupplier({ ...input, created_by: performedBy });

  await auditModel.appendAuditLog({
    supplier_id: supplier.supplier_id,
    action: 'SUPPLIER_REGISTERED',
    new_value: { legal_name: supplier.legal_name },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    { supplier_id: supplier.supplier_id, action: 'SUPPLIER_REGISTERED', correlation_id: correlationId },
    'Supplier registered',
  );

  return supplier;
}

export async function getSupplier(supplierId: string): Promise<SupplierRow> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');
  return supplier;
}

export { ListSuppliersOptions, ListSuppliersResult };

export async function listSuppliers(options: ListSuppliersOptions): Promise<ListSuppliersResult> {
  return supplierModel.listSuppliers(options);
}

export async function updateSupplier(
  supplierId: string,
  input: UpdateSupplierInput,
  performedBy: string,
  correlationId: string,
): Promise<SupplierRow> {
  const updated = await supplierModel.updateSupplier(supplierId, input);
  if (!updated) throw new NotFoundError('Supplier not found');

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'SUPPLIER_UPDATED',
    new_value: input,
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  return updated;
}

export async function transitionStatus(
  supplierId: string,
  newStatus: string,
  performedBy: string,
  correlationId: string,
): Promise<SupplierRow> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  const allowed = ALLOWED_TRANSITIONS[supplier.status] ?? [];
  if (!allowed.includes(newStatus)) {
    throw new UnprocessableError(
      'INVALID_STATUS_TRANSITION',
      `Transition from ${supplier.status} to ${newStatus} is not allowed`,
    );
  }

  const updated = await supplierModel.updateSupplierStatus(supplierId, newStatus);
  if (!updated) throw new NotFoundError('Supplier not found');

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'STATUS_CHANGED',
    old_value: { status: supplier.status },
    new_value: { status: newStatus },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      old_status: supplier.status,
      new_status: newStatus,
      action: 'STATUS_CHANGED',
      correlation_id: correlationId,
    },
    'Supplier status changed',
  );

  return updated;
}

import * as supplierModel from '../models/supplierModel';
import * as documentModel from '../models/documentModel';
import * as bankingModel from '../models/bankingModel';
import * as categoryModel from '../models/categoryModel';
import * as auditModel from '../models/auditModel';
import { NotFoundError } from '../utils/errors';
import { logger } from '../utils/logger';

export interface EligibilityResult {
  supplier_id: string;
  is_eligible: boolean;
  status: string;
  blocking_reasons: string[];
  categories: string[];
  checked_at: string;
}

export async function checkEligibility(
  supplierId: string,
  performedBy: string,
  correlationId: string,
): Promise<EligibilityResult> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  const blockingReasons: string[] = [];

  // 1. Status must be APPROVED
  if (supplier.status !== 'APPROVED') {
    blockingReasons.push('SUPPLIER_NOT_APPROVED');
  }

  // 2. Must not be SUSPENDED (may overlap with above — both reasons collected)
  if (supplier.status === 'SUSPENDED') {
    blockingReasons.push('SUSPENDED');
  }

  // 3 & 4. Compliance documents: verified and not expired
  const docs = await documentModel.getDocumentsBySupplier(supplierId);

  const unverifiedDocs = docs.filter((d) => !d.is_verified);
  if (unverifiedDocs.length > 0) {
    blockingReasons.push('UNVERIFIED_COMPLIANCE_DOCUMENT');
  }

  const todayUtc = new Date();
  todayUtc.setUTCHours(0, 0, 0, 0);
  const expiredDocs = docs.filter((d) => d.expiry_date !== null && d.expiry_date < todayUtc);
  if (expiredDocs.length > 0) {
    blockingReasons.push('EXPIRED_COMPLIANCE_DOCUMENT');
  }

  // 5. Banking info must be present
  const banking = await bankingModel.getBankingInfoBySupplier(supplierId);
  if (!banking) {
    blockingReasons.push('MISSING_BANKING_INFO');
  }

  // Categories are returned in the response but are NOT a blocking criterion
  const categories = await categoryModel.getCategoriesBySupplier(supplierId);
  const categoryCodes = categories.map((c) => c.category_code);

  const checkedAt = new Date().toISOString();

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'ELIGIBILITY_CHECKED',
    new_value: {
      is_eligible: blockingReasons.length === 0,
      blocking_reasons: blockingReasons,
    },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      is_eligible: blockingReasons.length === 0,
      blocking_reason_count: blockingReasons.length,
      action: 'ELIGIBILITY_CHECKED',
      correlation_id: correlationId,
    },
    'Eligibility checked',
  );

  return {
    supplier_id: supplierId,
    is_eligible: blockingReasons.length === 0,
    status: supplier.status,
    blocking_reasons: blockingReasons,
    categories: categoryCodes,
    checked_at: checkedAt,
  };
}

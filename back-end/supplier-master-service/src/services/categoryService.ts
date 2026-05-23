import * as categoryModel from '../models/categoryModel';
import * as supplierModel from '../models/supplierModel';
import * as auditModel from '../models/auditModel';
import { CategoryRow } from '../models/categoryModel';
import { NotFoundError, ForbiddenError } from '../utils/errors';
import { logger } from '../utils/logger';

export interface AddCategoryInput {
  category_code: string;
  category_name: string;
  is_primary: boolean;
}

export async function addCategory(
  supplierId: string,
  input: AddCategoryInput,
  performedBy: string,
  correlationId: string,
): Promise<CategoryRow> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  // Enforce single-primary invariant: clear any existing primary before setting a new one
  if (input.is_primary) {
    await categoryModel.clearPrimaryCategory(supplierId);
  }

  const category = await categoryModel.addCategory({
    supplier_id: supplierId,
    category_code: input.category_code,
    category_name: input.category_name,
    is_primary: input.is_primary,
  });

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'CATEGORY_ADDED',
    new_value: { mapping_id: category.mapping_id, category_code: category.category_code, is_primary: category.is_primary },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      mapping_id: category.mapping_id,
      category_code: category.category_code,
      action: 'CATEGORY_ADDED',
      correlation_id: correlationId,
    },
    'Category added',
  );

  return category;
}

export async function getCategories(supplierId: string): Promise<CategoryRow[]> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');
  return categoryModel.getCategoriesBySupplier(supplierId);
}

export async function removeCategory(
  supplierId: string,
  mappingId: string,
  performedBy: string,
  correlationId: string,
): Promise<void> {
  const category = await categoryModel.getCategoryByMappingId(mappingId);
  if (!category) throw new NotFoundError('Category mapping not found');

  if (category.supplier_id !== supplierId) {
    throw new ForbiddenError('UNAUTHORIZED_ACCESS', 'Category does not belong to this supplier');
  }

  await categoryModel.removeCategory(mappingId);

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'CATEGORY_REMOVED',
    old_value: { mapping_id: mappingId, category_code: category.category_code },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      mapping_id: mappingId,
      category_code: category.category_code,
      action: 'CATEGORY_REMOVED',
      correlation_id: correlationId,
    },
    'Category removed',
  );
}

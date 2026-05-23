import sql from 'mssql';
import { getPool } from '../database/connection';

export interface CategoryRow {
  mapping_id: string;
  supplier_id: string;
  category_code: string;
  category_name: string;
  is_primary: boolean;
  added_at: Date;
}

export interface AddCategoryInput {
  supplier_id: string;
  category_code: string;
  category_name: string;
  is_primary: boolean;
}

function mapRow(row: Record<string, unknown>): CategoryRow {
  return {
    mapping_id: row['mapping_id'] as string,
    supplier_id: row['supplier_id'] as string,
    category_code: row['category_code'] as string,
    category_name: row['category_name'] as string,
    is_primary: Boolean(row['is_primary']),
    added_at: row['added_at'] as Date,
  };
}

export async function addCategory(input: AddCategoryInput): Promise<CategoryRow> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, input.supplier_id)
    .input('categoryCode', sql.NVarChar(50), input.category_code)
    .input('categoryName', sql.NVarChar(255), input.category_name)
    .input('isPrimary', sql.Bit, input.is_primary ? 1 : 0)
    .query<Record<string, unknown>>(`
      INSERT INTO supplier_categories
        (mapping_id, supplier_id, category_code, category_name, is_primary, added_at)
      OUTPUT INSERTED.*
      VALUES
        (NEWID(), @supplierId, @categoryCode, @categoryName, @isPrimary, GETUTCDATE())
    `);
  return mapRow(result.recordset[0]);
}

export async function getCategoriesBySupplier(supplierId: string): Promise<CategoryRow[]> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query<Record<string, unknown>>(`
      SELECT *
      FROM supplier_categories
      WHERE supplier_id = @supplierId
      ORDER BY is_primary DESC, added_at ASC
    `);
  return result.recordset.map(mapRow);
}

export async function getCategoryByMappingId(mappingId: string): Promise<CategoryRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('mappingId', sql.UniqueIdentifier, mappingId)
    .query<Record<string, unknown>>(
      'SELECT * FROM supplier_categories WHERE mapping_id = @mappingId',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function removeCategory(mappingId: string): Promise<void> {
  const pool = await getPool();
  await pool
    .request()
    .input('mappingId', sql.UniqueIdentifier, mappingId)
    .query('DELETE FROM supplier_categories WHERE mapping_id = @mappingId');
}

export async function getPrimaryCategory(supplierId: string): Promise<CategoryRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query<Record<string, unknown>>(`
      SELECT TOP 1 *
      FROM supplier_categories
      WHERE supplier_id = @supplierId
        AND is_primary = 1
    `);
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function clearPrimaryCategory(supplierId: string): Promise<void> {
  const pool = await getPool();
  await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query(`
      UPDATE supplier_categories
      SET is_primary = 0
      WHERE supplier_id = @supplierId
        AND is_primary = 1
    `);
}

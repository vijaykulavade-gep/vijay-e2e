import sql from 'mssql';
import { getPool } from '../database/connection';

export interface SupplierRow {
  supplier_id: string;
  legal_name: string;
  trading_name: string | null;
  tax_id: string;
  country_of_registration: string;
  status: string;
  primary_contact_email: string;
  primary_contact_name: string;
  website_url: string | null;
  created_at: Date;
  updated_at: Date;
  created_by: string;
}

export interface CreateSupplierInput {
  legal_name: string;
  trading_name?: string | null;
  tax_id: string;
  country_of_registration: string;
  primary_contact_email: string;
  primary_contact_name: string;
  website_url?: string | null;
  created_by: string;
}

export interface UpdateSupplierInput {
  trading_name?: string | null;
  primary_contact_name?: string;
  website_url?: string | null;
}

export interface ListSuppliersOptions {
  status?: string;
  category_code?: string;
  country?: string;
  page: number;
  page_size: number;
}

export interface ListSuppliersResult {
  suppliers: SupplierRow[];
  total: number;
}

function mapRow(row: Record<string, unknown>): SupplierRow {
  return {
    supplier_id: row['supplier_id'] as string,
    legal_name: row['legal_name'] as string,
    trading_name: (row['trading_name'] as string | null) ?? null,
    tax_id: row['tax_id'] as string,
    country_of_registration: (row['country_of_registration'] as string).trim(),
    status: row['status'] as string,
    primary_contact_email: row['primary_contact_email'] as string,
    primary_contact_name: row['primary_contact_name'] as string,
    website_url: (row['website_url'] as string | null) ?? null,
    created_at: row['created_at'] as Date,
    updated_at: row['updated_at'] as Date,
    created_by: row['created_by'] as string,
  };
}

export async function createSupplier(input: CreateSupplierInput): Promise<SupplierRow> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('legalName', sql.NVarChar(255), input.legal_name)
    .input('tradingName', sql.NVarChar(255), input.trading_name ?? null)
    .input('taxId', sql.NVarChar(50), input.tax_id)
    .input('country', sql.NChar(2), input.country_of_registration)
    .input('email', sql.NVarChar(255), input.primary_contact_email)
    .input('contactName', sql.NVarChar(255), input.primary_contact_name)
    .input('websiteUrl', sql.NVarChar(500), input.website_url ?? null)
    .input('createdBy', sql.NVarChar(100), input.created_by)
    .query<Record<string, unknown>>(`
      INSERT INTO suppliers
        (supplier_id, legal_name, trading_name, tax_id, country_of_registration,
         status, primary_contact_email, primary_contact_name, website_url,
         created_at, updated_at, created_by)
      OUTPUT INSERTED.*
      VALUES
        (NEWID(), @legalName, @tradingName, @taxId, @country,
         'PENDING', @email, @contactName, @websiteUrl,
         GETUTCDATE(), GETUTCDATE(), @createdBy)
    `);
  return mapRow(result.recordset[0]);
}

export async function getSupplierById(supplierId: string): Promise<SupplierRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query<Record<string, unknown>>(
      'SELECT * FROM suppliers WHERE supplier_id = @supplierId',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function getSupplierByTaxId(taxId: string): Promise<SupplierRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('taxId', sql.NVarChar(50), taxId)
    .query<Record<string, unknown>>(
      'SELECT * FROM suppliers WHERE tax_id = @taxId',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function getSupplierByEmail(email: string): Promise<SupplierRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('email', sql.NVarChar(255), email)
    .query<Record<string, unknown>>(
      'SELECT * FROM suppliers WHERE primary_contact_email = @email',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function listSuppliers(options: ListSuppliersOptions): Promise<ListSuppliersResult> {
  const pool = await getPool();
  const offset = (options.page - 1) * options.page_size;

  type ListRow = Record<string, unknown> & { total_count: number };
  const result = await pool
    .request()
    .input('status', sql.NVarChar(20), options.status ?? null)
    .input('categoryCode', sql.NVarChar(50), options.category_code ?? null)
    .input('country', sql.NChar(2), options.country ?? null)
    .input('offset', sql.Int, offset)
    .input('pageSize', sql.Int, options.page_size)
    .query<ListRow>(`
      SELECT s.*, COUNT(*) OVER() AS total_count
      FROM suppliers s
      WHERE (@status IS NULL OR s.status = @status)
        AND (@country IS NULL OR s.country_of_registration = @country)
        AND (
          @categoryCode IS NULL OR EXISTS (
            SELECT 1 FROM supplier_categories sc
            WHERE sc.supplier_id = s.supplier_id
              AND sc.category_code = @categoryCode
          )
        )
      ORDER BY s.created_at DESC
      OFFSET @offset ROWS FETCH NEXT @pageSize ROWS ONLY
    `);

  const total = result.recordset.length > 0 ? result.recordset[0].total_count : 0;
  return {
    suppliers: result.recordset.map(mapRow),
    total,
  };
}

export async function updateSupplier(
  supplierId: string,
  input: UpdateSupplierInput,
): Promise<SupplierRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .input('tradingName', sql.NVarChar(255), input.trading_name ?? null)
    .input('contactName', sql.NVarChar(255), input.primary_contact_name ?? null)
    .input('websiteUrl', sql.NVarChar(500), input.website_url ?? null)
    .query<Record<string, unknown>>(`
      UPDATE suppliers
      SET
        trading_name         = COALESCE(@tradingName, trading_name),
        primary_contact_name = COALESCE(@contactName, primary_contact_name),
        website_url          = COALESCE(@websiteUrl, website_url),
        updated_at           = GETUTCDATE()
      OUTPUT INSERTED.*
      WHERE supplier_id = @supplierId
    `);
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function updateSupplierStatus(
  supplierId: string,
  newStatus: string,
): Promise<SupplierRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .input('newStatus', sql.NVarChar(20), newStatus)
    .query<Record<string, unknown>>(`
      UPDATE suppliers
      SET status = @newStatus, updated_at = GETUTCDATE()
      OUTPUT INSERTED.*
      WHERE supplier_id = @supplierId
    `);
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

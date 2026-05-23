import sql from 'mssql';
import { getPool } from '../database/connection';

export interface DocumentRow {
  document_id: string;
  supplier_id: string;
  document_type: string;
  document_url: string;
  expiry_date: Date | null;
  is_verified: boolean;
  verified_by: string | null;
  verified_at: Date | null;
  uploaded_at: Date;
}

export interface CreateDocumentInput {
  supplier_id: string;
  document_type: string;
  document_url: string;
  expiry_date?: string | null;
}

function mapRow(row: Record<string, unknown>): DocumentRow {
  return {
    document_id: row['document_id'] as string,
    supplier_id: row['supplier_id'] as string,
    document_type: row['document_type'] as string,
    document_url: row['document_url'] as string,
    expiry_date: (row['expiry_date'] as Date | null) ?? null,
    is_verified: Boolean(row['is_verified']),
    verified_by: (row['verified_by'] as string | null) ?? null,
    verified_at: (row['verified_at'] as Date | null) ?? null,
    uploaded_at: row['uploaded_at'] as Date,
  };
}

export async function createDocument(input: CreateDocumentInput): Promise<DocumentRow> {
  const pool = await getPool();
  const expiryDate = input.expiry_date ? new Date(input.expiry_date) : null;
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, input.supplier_id)
    .input('documentType', sql.NVarChar(50), input.document_type)
    .input('documentUrl', sql.NVarChar(1000), input.document_url)
    .input('expiryDate', sql.Date, expiryDate)
    .query<Record<string, unknown>>(`
      INSERT INTO supplier_compliance_documents
        (document_id, supplier_id, document_type, document_url,
         expiry_date, is_verified, uploaded_at)
      OUTPUT INSERTED.*
      VALUES
        (NEWID(), @supplierId, @documentType, @documentUrl,
         @expiryDate, 0, GETUTCDATE())
    `);
  return mapRow(result.recordset[0]);
}

export async function getDocumentsBySupplier(supplierId: string): Promise<DocumentRow[]> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query<Record<string, unknown>>(`
      SELECT *
      FROM supplier_compliance_documents
      WHERE supplier_id = @supplierId
      ORDER BY uploaded_at DESC
    `);
  return result.recordset.map(mapRow);
}

export async function getDocumentById(documentId: string): Promise<DocumentRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('documentId', sql.UniqueIdentifier, documentId)
    .query<Record<string, unknown>>(
      'SELECT * FROM supplier_compliance_documents WHERE document_id = @documentId',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

export async function verifyDocument(
  documentId: string,
  verifiedBy: string,
): Promise<DocumentRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('documentId', sql.UniqueIdentifier, documentId)
    .input('verifiedBy', sql.NVarChar(100), verifiedBy)
    .query<Record<string, unknown>>(`
      UPDATE supplier_compliance_documents
      SET is_verified = 1,
          verified_by = @verifiedBy,
          verified_at = GETUTCDATE()
      OUTPUT INSERTED.*
      WHERE document_id = @documentId
        AND is_verified = 0
    `);
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

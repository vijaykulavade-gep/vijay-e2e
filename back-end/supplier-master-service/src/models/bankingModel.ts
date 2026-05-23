import sql from 'mssql';
import { getPool } from '../database/connection';

export interface BankingRow {
  banking_id: string;
  supplier_id: string;
  bank_name: string;
  account_number_encrypted: string;
  routing_number_encrypted: string;
  swift_code: string | null;
  currency: string;
  created_at: Date;
}

export interface UpsertBankingInput {
  supplier_id: string;
  bank_name: string;
  account_number_encrypted: string;
  routing_number_encrypted: string;
  swift_code?: string | null;
  currency: string;
}

function mapRow(row: Record<string, unknown>): BankingRow {
  return {
    banking_id: row['banking_id'] as string,
    supplier_id: row['supplier_id'] as string,
    bank_name: row['bank_name'] as string,
    account_number_encrypted: row['account_number_encrypted'] as string,
    routing_number_encrypted: row['routing_number_encrypted'] as string,
    swift_code: (row['swift_code'] as string | null) ?? null,
    currency: (row['currency'] as string).trim(),
    created_at: row['created_at'] as Date,
  };
}

export async function upsertBankingInfo(input: UpsertBankingInput): Promise<BankingRow> {
  const pool = await getPool();
  await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, input.supplier_id)
    .input('bankName', sql.NVarChar(255), input.bank_name)
    .input('accountEncrypted', sql.NVarChar(500), input.account_number_encrypted)
    .input('routingEncrypted', sql.NVarChar(500), input.routing_number_encrypted)
    .input('swiftCode', sql.NVarChar(20), input.swift_code ?? null)
    .input('currency', sql.NChar(3), input.currency)
    .query(`
      MERGE INTO supplier_banking_info WITH (HOLDLOCK) AS target
      USING (SELECT @supplierId AS supplier_id) AS source
        ON target.supplier_id = source.supplier_id
      WHEN MATCHED THEN
        UPDATE SET
          bank_name                = @bankName,
          account_number_encrypted = @accountEncrypted,
          routing_number_encrypted = @routingEncrypted,
          swift_code               = @swiftCode,
          currency                 = @currency
      WHEN NOT MATCHED THEN
        INSERT (banking_id, supplier_id, bank_name, account_number_encrypted,
                routing_number_encrypted, swift_code, currency, created_at)
        VALUES (NEWID(), @supplierId, @bankName, @accountEncrypted,
                @routingEncrypted, @swiftCode, @currency, GETUTCDATE());
    `);

  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, input.supplier_id)
    .query<Record<string, unknown>>(
      'SELECT * FROM supplier_banking_info WHERE supplier_id = @supplierId',
    );
  return mapRow(result.recordset[0]);
}

export async function getBankingInfoBySupplier(supplierId: string): Promise<BankingRow | null> {
  const pool = await getPool();
  const result = await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, supplierId)
    .query<Record<string, unknown>>(
      'SELECT * FROM supplier_banking_info WHERE supplier_id = @supplierId',
    );
  const row = result.recordset[0];
  return row ? mapRow(row) : null;
}

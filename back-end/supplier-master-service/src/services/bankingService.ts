import * as bankingModel from '../models/bankingModel';
import * as supplierModel from '../models/supplierModel';
import * as auditModel from '../models/auditModel';
import { encrypt, decrypt } from '../utils/encryption';
import { NotFoundError } from '../utils/errors';
import { logger } from '../utils/logger';

export interface SaveBankingInput {
  bank_name: string;
  account_number: string;
  routing_number: string;
  swift_code?: string | null;
  currency: string;
}

export interface BankingInfoResponse {
  banking_id: string;
  supplier_id: string;
  bank_name: string;
  account_number_masked: string;
  routing_number_masked: string;
  swift_code: string | null;
  currency: string;
  created_at: Date;
}

function maskValue(decrypted: string): string {
  const visible = decrypted.slice(-4).padStart(decrypted.length, '*');
  return visible.length >= 4 ? `****${decrypted.slice(-4)}` : '****';
}

function toResponse(row: bankingModel.BankingRow): BankingInfoResponse {
  const accountDecrypted = decrypt(row.account_number_encrypted);
  const routingDecrypted = decrypt(row.routing_number_encrypted);
  return {
    banking_id: row.banking_id,
    supplier_id: row.supplier_id,
    bank_name: row.bank_name,
    account_number_masked: maskValue(accountDecrypted),
    routing_number_masked: maskValue(routingDecrypted),
    swift_code: row.swift_code,
    currency: row.currency,
    created_at: row.created_at,
  };
}

export async function saveBankingInfo(
  supplierId: string,
  input: SaveBankingInput,
  performedBy: string,
  correlationId: string,
): Promise<BankingInfoResponse> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  const row = await bankingModel.upsertBankingInfo({
    supplier_id: supplierId,
    bank_name: input.bank_name,
    account_number_encrypted: encrypt(input.account_number),
    routing_number_encrypted: encrypt(input.routing_number),
    swift_code: input.swift_code ?? null,
    currency: input.currency,
  });

  await auditModel.appendAuditLog({
    supplier_id: supplierId,
    action: 'BANKING_INFO_ADDED',
    new_value: { bank_name: input.bank_name, currency: input.currency },
    performed_by: performedBy,
    correlation_id: correlationId,
  });

  logger.info(
    {
      supplier_id: supplierId,
      action: 'BANKING_INFO_ADDED',
      correlation_id: correlationId,
    },
    'Banking info saved',
  );

  return toResponse(row);
}

export async function getBankingInfo(supplierId: string): Promise<BankingInfoResponse> {
  const supplier = await supplierModel.getSupplierById(supplierId);
  if (!supplier) throw new NotFoundError('Supplier not found');

  const row = await bankingModel.getBankingInfoBySupplier(supplierId);
  if (!row) throw new NotFoundError('Banking information not found for this supplier');

  return toResponse(row);
}

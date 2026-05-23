import * as bankingModel from '../../../src/models/bankingModel';
import * as supplierModel from '../../../src/models/supplierModel';
import * as auditModel from '../../../src/models/auditModel';
import { saveBankingInfo, getBankingInfo } from '../../../src/services/bankingService';
import { NotFoundError } from '../../../src/utils/errors';
import { encrypt } from '../../../src/utils/encryption';
import type { SupplierRow } from '../../../src/models/supplierModel';
import type { BankingRow } from '../../../src/models/bankingModel';

jest.mock('../../../src/models/bankingModel');
jest.mock('../../../src/models/supplierModel');
jest.mock('../../../src/models/auditModel');

const mockBanking = bankingModel as jest.Mocked<typeof bankingModel>;
const mockSup = supplierModel as jest.Mocked<typeof supplierModel>;
const mockAudit = auditModel as jest.Mocked<typeof auditModel>;

function makeSupplier(): SupplierRow {
  return {
    supplier_id: 'sup-1', legal_name: 'Acme', trading_name: null, tax_id: 'T1',
    country_of_registration: 'US', primary_contact_email: 'a@b.com', primary_contact_name: 'A',
    website_url: null, status: 'APPROVED', created_by: 'u1', created_at: new Date(), updated_at: new Date(),
  };
}

function makeBankingRow(accountNum = '123456789', routingNum = '987654321'): BankingRow {
  return {
    banking_id: 'bank-1', supplier_id: 'sup-1', bank_name: 'First Bank',
    account_number_encrypted: encrypt(accountNum),
    routing_number_encrypted: encrypt(routingNum),
    swift_code: null, currency: 'USD', created_at: new Date(),
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAudit.appendAuditLog.mockResolvedValue(undefined);
});

// ── saveBankingInfo ───────────────────────────────────────────────────────────

describe('saveBankingInfo', () => {
  const input = {
    bank_name: 'First Bank',
    account_number: '123456789',
    routing_number: '987654321',
    currency: 'USD',
  };

  it('encrypts account/routing numbers and returns masked values', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    mockBanking.upsertBankingInfo.mockResolvedValue(makeBankingRow());

    const result = await saveBankingInfo('sup-1', input, 'u1', 'corr-1');

    // Verify model was called with encrypted (not plaintext) values
    const upsertCall = mockBanking.upsertBankingInfo.mock.calls[0][0];
    expect(upsertCall.account_number_encrypted).not.toBe('123456789');
    expect(upsertCall.account_number_encrypted).toMatch(/^[0-9a-f]{32}:/);

    // Returned values should be masked
    expect(result.account_number_masked).toBe('****6789');
    expect(result.routing_number_masked).toBe('****4321');
  });

  it('appends BANKING_INFO_ADDED audit log (without account numbers)', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    mockBanking.upsertBankingInfo.mockResolvedValue(makeBankingRow());

    await saveBankingInfo('sup-1', input, 'u1', 'corr-1');

    expect(mockAudit.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({
        action: 'BANKING_INFO_ADDED',
        new_value: expect.objectContaining({ bank_name: 'First Bank', currency: 'USD' }),
      }),
    );
    // Audit log must not contain account numbers
    const auditCall = mockAudit.appendAuditLog.mock.calls[0][0];
    const auditJson = JSON.stringify(auditCall.new_value);
    expect(auditJson).not.toContain('123456789');
    expect(auditJson).not.toContain('987654321');
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSup.getSupplierById.mockResolvedValue(null);

    await expect(saveBankingInfo('missing', input, 'u1', 'corr-1')).rejects.toBeInstanceOf(NotFoundError);
    expect(mockBanking.upsertBankingInfo).not.toHaveBeenCalled();
  });
});

// ── getBankingInfo ────────────────────────────────────────────────────────────

describe('getBankingInfo', () => {
  it('returns masked banking info without exposing plaintext', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBankingRow('123456789', '987654321'));

    const result = await getBankingInfo('sup-1');

    expect(result.account_number_masked).toBe('****6789');
    expect(result.routing_number_masked).toBe('****4321');
    // The response interface does not have unmasked fields — type-safe by design
    expect(result).not.toHaveProperty('account_number_encrypted');
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSup.getSupplierById.mockResolvedValue(null);

    await expect(getBankingInfo('missing')).rejects.toBeInstanceOf(NotFoundError);
  });

  it('throws NotFoundError when no banking record exists for the supplier', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(null);

    await expect(getBankingInfo('sup-1')).rejects.toBeInstanceOf(NotFoundError);
  });
});

// ── masking edge cases ────────────────────────────────────────────────────────

describe('masking edge cases', () => {
  it('returns **** for account numbers shorter than 4 chars', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBankingRow('12', '34'));

    const result = await getBankingInfo('sup-1');
    // maskValue returns '****' when decrypted length < 4 (no visible last-4 digits)
    expect(result.account_number_masked).toBe('****');
    expect(result.routing_number_masked).toBe('****');
  });
});

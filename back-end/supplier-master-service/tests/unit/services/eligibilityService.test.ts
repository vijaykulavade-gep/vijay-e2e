import * as supplierModel from '../../../src/models/supplierModel';
import * as documentModel from '../../../src/models/documentModel';
import * as bankingModel from '../../../src/models/bankingModel';
import * as categoryModel from '../../../src/models/categoryModel';
import * as auditModel from '../../../src/models/auditModel';
import { checkEligibility } from '../../../src/services/eligibilityService';
import { NotFoundError } from '../../../src/utils/errors';
import type { SupplierRow } from '../../../src/models/supplierModel';
import type { DocumentRow } from '../../../src/models/documentModel';
import type { BankingRow } from '../../../src/models/bankingModel';
import type { CategoryRow } from '../../../src/models/categoryModel';

jest.mock('../../../src/models/supplierModel');
jest.mock('../../../src/models/documentModel');
jest.mock('../../../src/models/bankingModel');
jest.mock('../../../src/models/categoryModel');
jest.mock('../../../src/models/auditModel');

const mockSupplier = supplierModel as jest.Mocked<typeof supplierModel>;
const mockDocument = documentModel as jest.Mocked<typeof documentModel>;
const mockBanking = bankingModel as jest.Mocked<typeof bankingModel>;
const mockCategory = categoryModel as jest.Mocked<typeof categoryModel>;
const mockAudit = auditModel as jest.Mocked<typeof auditModel>;

function makeSupplier(status = 'APPROVED'): SupplierRow {
  return {
    supplier_id: 'sup-1', legal_name: 'Acme', trading_name: null, tax_id: 'T1',
    country_of_registration: 'US', primary_contact_email: 'a@b.com', primary_contact_name: 'A',
    website_url: null, status, created_by: 'u1', created_at: new Date(), updated_at: new Date(),
  };
}

function makeDoc(overrides: Partial<DocumentRow> = {}): DocumentRow {
  const futureDate = new Date();
  futureDate.setFullYear(futureDate.getFullYear() + 1);
  return {
    document_id: 'doc-1', supplier_id: 'sup-1', document_type: 'TAX_CERT',
    document_url: 'https://storage/doc', expiry_date: futureDate,
    is_verified: true, verified_by: 'admin-1', verified_at: new Date(),
    uploaded_at: new Date(), ...overrides,
  };
}

function makeBanking(): BankingRow {
  return {
    banking_id: 'bank-1', supplier_id: 'sup-1', bank_name: 'First Bank',
    account_number_encrypted: 'iv:data', routing_number_encrypted: 'iv:data2',
    swift_code: null, currency: 'USD', created_at: new Date(),
  };
}

function makeCategory(): CategoryRow {
  return {
    mapping_id: 'cat-1', supplier_id: 'sup-1', category_code: 'IT',
    category_name: 'IT Services', is_primary: true, added_at: new Date(),
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAudit.appendAuditLog.mockResolvedValue(undefined);
  mockCategory.getCategoriesBySupplier.mockResolvedValue([makeCategory()]);
});

async function check() {
  return checkEligibility('sup-1', 'caller-1', 'corr-1');
}

describe('checkEligibility', () => {
  it('returns is_eligible: true when all criteria pass', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.is_eligible).toBe(true);
    expect(result.blocking_reasons).toHaveLength(0);
    expect(result.status).toBe('APPROVED');
  });

  it('adds SUPPLIER_NOT_APPROVED when status is PENDING', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('PENDING'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('SUPPLIER_NOT_APPROVED');
    expect(result.blocking_reasons).not.toContain('SUSPENDED');
  });

  it('adds both SUPPLIER_NOT_APPROVED and SUSPENDED when status is SUSPENDED', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('SUSPENDED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('SUPPLIER_NOT_APPROVED');
    expect(result.blocking_reasons).toContain('SUSPENDED');
  });

  it('adds UNVERIFIED_COMPLIANCE_DOCUMENT when a document is not verified', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc({ is_verified: false })]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('UNVERIFIED_COMPLIANCE_DOCUMENT');
  });

  it('adds EXPIRED_COMPLIANCE_DOCUMENT when a verified document is past its expiry', async () => {
    const pastDate = new Date();
    pastDate.setFullYear(pastDate.getFullYear() - 1);
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc({ expiry_date: pastDate })]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('EXPIRED_COMPLIANCE_DOCUMENT');
  });

  it('does NOT flag a document expiring today as expired', async () => {
    const today = new Date();
    today.setUTCHours(12, 0, 0, 0); // later today — should NOT be expired
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc({ expiry_date: today })]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    const result = await check();

    expect(result.blocking_reasons).not.toContain('EXPIRED_COMPLIANCE_DOCUMENT');
  });

  it('adds MISSING_BANKING_INFO when no banking record exists', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(null);

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('MISSING_BANKING_INFO');
  });

  it('collects all blocking reasons without short-circuiting', async () => {
    const pastDate = new Date();
    pastDate.setFullYear(pastDate.getFullYear() - 1);
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('SUSPENDED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([
      makeDoc({ is_verified: false }),
      makeDoc({ expiry_date: pastDate }),
    ]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(null);

    const result = await check();

    expect(result.is_eligible).toBe(false);
    expect(result.blocking_reasons).toContain('SUPPLIER_NOT_APPROVED');
    expect(result.blocking_reasons).toContain('SUSPENDED');
    expect(result.blocking_reasons).toContain('UNVERIFIED_COMPLIANCE_DOCUMENT');
    expect(result.blocking_reasons).toContain('EXPIRED_COMPLIANCE_DOCUMENT');
    expect(result.blocking_reasons).toContain('MISSING_BANKING_INFO');
  });

  it('includes categories in the result (non-blocking)', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());
    mockCategory.getCategoriesBySupplier.mockResolvedValue([
      { ...makeCategory(), category_code: 'IT' },
      { ...makeCategory(), mapping_id: 'cat-2', category_code: 'MFGT' },
    ]);

    const result = await check();

    expect(result.categories).toEqual(expect.arrayContaining(['IT', 'MFGT']));
    expect(result.is_eligible).toBe(true);
  });

  it('appends ELIGIBILITY_CHECKED audit log entry', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier('APPROVED'));
    mockDocument.getDocumentsBySupplier.mockResolvedValue([makeDoc()]);
    mockBanking.getBankingInfoBySupplier.mockResolvedValue(makeBanking());

    await check();

    expect(mockAudit.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: 'ELIGIBILITY_CHECKED', supplier_id: 'sup-1' }),
    );
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(null);

    await expect(check()).rejects.toBeInstanceOf(NotFoundError);
  });
});

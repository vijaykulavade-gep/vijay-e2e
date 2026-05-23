import * as supplierModel from '../../../src/models/supplierModel';
import * as auditModel from '../../../src/models/auditModel';
import {
  registerSupplier,
  getSupplier,
  listSuppliers,
  updateSupplier,
  transitionStatus,
} from '../../../src/services/supplierService';
import { NotFoundError } from '../../../src/utils/errors';
import type { SupplierRow } from '../../../src/models/supplierModel';

jest.mock('../../../src/models/supplierModel');
jest.mock('../../../src/models/auditModel');

const mockSupplierModel = supplierModel as jest.Mocked<typeof supplierModel>;
const mockAuditModel = auditModel as jest.Mocked<typeof auditModel>;

function makeSupplier(overrides: Partial<SupplierRow> = {}): SupplierRow {
  return {
    supplier_id: 'sup-uuid-1',
    legal_name: 'Acme Corp',
    trading_name: null,
    tax_id: 'TAX-001',
    country_of_registration: 'US',
    primary_contact_email: 'acme@example.com',
    primary_contact_name: 'Alice',
    website_url: null,
    status: 'PENDING',
    created_by: 'user-1',
    created_at: new Date(),
    updated_at: new Date(),
    ...overrides,
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAuditModel.appendAuditLog.mockResolvedValue(undefined);
});

// ── registerSupplier ──────────────────────────────────────────────────────────

describe('registerSupplier', () => {
  const input = {
    legal_name: 'Acme Corp',
    tax_id: 'TAX-001',
    country_of_registration: 'US',
    primary_contact_email: 'acme@example.com',
    primary_contact_name: 'Alice',
  };

  it('creates a supplier and appends audit log on success', async () => {
    mockSupplierModel.getSupplierByTaxId.mockResolvedValue(null);
    mockSupplierModel.getSupplierByEmail.mockResolvedValue(null);
    const row = makeSupplier();
    mockSupplierModel.createSupplier.mockResolvedValue(row);

    const result = await registerSupplier(input, 'user-1', 'corr-1');

    expect(result).toBe(row);
    expect(mockSupplierModel.createSupplier).toHaveBeenCalledWith({ ...input, created_by: 'user-1' });
    expect(mockAuditModel.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: 'SUPPLIER_REGISTERED', supplier_id: row.supplier_id }),
    );
  });

  it('throws DUPLICATE_TAX_ID when tax_id already exists', async () => {
    mockSupplierModel.getSupplierByTaxId.mockResolvedValue(makeSupplier());
    mockSupplierModel.getSupplierByEmail.mockResolvedValue(null);

    await expect(registerSupplier(input, 'user-1', 'corr-1')).rejects.toMatchObject({
      statusCode: 409,
      code: 'DUPLICATE_TAX_ID',
    });
    expect(mockSupplierModel.createSupplier).not.toHaveBeenCalled();
  });

  it('throws DUPLICATE_EMAIL when email already exists', async () => {
    mockSupplierModel.getSupplierByTaxId.mockResolvedValue(null);
    mockSupplierModel.getSupplierByEmail.mockResolvedValue(makeSupplier());

    await expect(registerSupplier(input, 'user-1', 'corr-1')).rejects.toMatchObject({
      statusCode: 409,
      code: 'DUPLICATE_EMAIL',
    });
    expect(mockSupplierModel.createSupplier).not.toHaveBeenCalled();
  });
});

// ── getSupplier ───────────────────────────────────────────────────────────────

describe('getSupplier', () => {
  it('returns the supplier when found', async () => {
    const row = makeSupplier();
    mockSupplierModel.getSupplierById.mockResolvedValue(row);

    await expect(getSupplier('sup-uuid-1')).resolves.toBe(row);
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSupplierModel.getSupplierById.mockResolvedValue(null);

    await expect(getSupplier('missing-id')).rejects.toBeInstanceOf(NotFoundError);
  });
});

// ── listSuppliers ─────────────────────────────────────────────────────────────

describe('listSuppliers', () => {
  it('delegates to supplierModel.listSuppliers', async () => {
    const result = { suppliers: [makeSupplier()], total: 1 };
    mockSupplierModel.listSuppliers.mockResolvedValue(result);

    await expect(listSuppliers({ page: 1, page_size: 20 })).resolves.toBe(result);
    expect(mockSupplierModel.listSuppliers).toHaveBeenCalledWith({ page: 1, page_size: 20 });
  });
});

// ── updateSupplier ────────────────────────────────────────────────────────────

describe('updateSupplier', () => {
  it('returns updated supplier and appends audit log', async () => {
    const updated = makeSupplier({ trading_name: 'Acme LLC' });
    mockSupplierModel.updateSupplier.mockResolvedValue(updated);

    const result = await updateSupplier('sup-uuid-1', { trading_name: 'Acme LLC' }, 'user-1', 'corr-1');

    expect(result).toBe(updated);
    expect(mockAuditModel.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: 'SUPPLIER_UPDATED' }),
    );
  });

  it('throws NotFoundError when model returns null', async () => {
    mockSupplierModel.updateSupplier.mockResolvedValue(null);

    await expect(updateSupplier('missing', {}, 'user-1', 'corr-1')).rejects.toBeInstanceOf(NotFoundError);
  });
});

// ── transitionStatus ──────────────────────────────────────────────────────────

describe('transitionStatus', () => {
  const VALID_TRANSITIONS: [string, string][] = [
    ['PENDING', 'UNDER_REVIEW'],
    ['UNDER_REVIEW', 'APPROVED'],
    ['UNDER_REVIEW', 'REJECTED'],
    ['UNDER_REVIEW', 'PENDING'],
    ['APPROVED', 'SUSPENDED'],
    ['SUSPENDED', 'APPROVED'],
  ];

  test.each(VALID_TRANSITIONS)('allows %s → %s', async (from, to) => {
    const supplier = makeSupplier({ status: from });
    const updated = makeSupplier({ status: to });
    mockSupplierModel.getSupplierById.mockResolvedValue(supplier);
    mockSupplierModel.updateSupplierStatus.mockResolvedValue(updated);

    const result = await transitionStatus('sup-uuid-1', to, 'user-1', 'corr-1');

    expect(result.status).toBe(to);
    expect(mockAuditModel.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({
        action: 'STATUS_CHANGED',
        old_value: { status: from },
        new_value: { status: to },
      }),
    );
  });

  const INVALID_TRANSITIONS: [string, string][] = [
    ['PENDING', 'APPROVED'],
    ['PENDING', 'REJECTED'],
    ['PENDING', 'SUSPENDED'],
    ['APPROVED', 'PENDING'],
    ['APPROVED', 'REJECTED'],
    ['REJECTED', 'PENDING'],
    ['REJECTED', 'APPROVED'],
    ['REJECTED', 'UNDER_REVIEW'],
    ['SUSPENDED', 'PENDING'],
    ['SUSPENDED', 'REJECTED'],
  ];

  test.each(INVALID_TRANSITIONS)('rejects %s → %s with INVALID_STATUS_TRANSITION', async (from, to) => {
    mockSupplierModel.getSupplierById.mockResolvedValue(makeSupplier({ status: from }));

    await expect(transitionStatus('sup-uuid-1', to, 'user-1', 'corr-1')).rejects.toMatchObject({
      statusCode: 422,
      code: 'INVALID_STATUS_TRANSITION',
    });
    expect(mockSupplierModel.updateSupplierStatus).not.toHaveBeenCalled();
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSupplierModel.getSupplierById.mockResolvedValue(null);

    await expect(transitionStatus('missing', 'UNDER_REVIEW', 'user-1', 'corr-1')).rejects.toBeInstanceOf(NotFoundError);
  });
});

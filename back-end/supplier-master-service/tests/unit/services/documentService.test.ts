import * as documentModel from '../../../src/models/documentModel';
import * as supplierModel from '../../../src/models/supplierModel';
import * as auditModel from '../../../src/models/auditModel';
import {
  isValidDocumentType,
  uploadDocument,
  getDocuments,
  verifyDocument,
} from '../../../src/services/documentService';
import { NotFoundError } from '../../../src/utils/errors';
import type { DocumentRow } from '../../../src/models/documentModel';
import type { SupplierRow } from '../../../src/models/supplierModel';

jest.mock('../../../src/models/documentModel');
jest.mock('../../../src/models/supplierModel');
jest.mock('../../../src/models/auditModel');

const mockDoc = documentModel as jest.Mocked<typeof documentModel>;
const mockSup = supplierModel as jest.Mocked<typeof supplierModel>;
const mockAudit = auditModel as jest.Mocked<typeof auditModel>;

function makeSupplier(): SupplierRow {
  return {
    supplier_id: 'sup-1', legal_name: 'Acme', trading_name: null, tax_id: 'T1',
    country_of_registration: 'US', primary_contact_email: 'a@b.com', primary_contact_name: 'A',
    website_url: null, status: 'APPROVED', created_by: 'u1', created_at: new Date(), updated_at: new Date(),
  };
}

function makeDocument(overrides: Partial<DocumentRow> = {}): DocumentRow {
  return {
    document_id: 'doc-1', supplier_id: 'sup-1', document_type: 'TAX_CERT',
    document_url: 'https://storage/doc', expiry_date: null,
    is_verified: false, verified_by: null, verified_at: null,
    uploaded_at: new Date(), ...overrides,
  };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAudit.appendAuditLog.mockResolvedValue(undefined);
});

// ── isValidDocumentType ───────────────────────────────────────────────────────

describe('isValidDocumentType', () => {
  it.each(['TAX_CERT', 'INSURANCE', 'BANK_LETTER', 'ISO_CERT', 'FINANCIAL_STATEMENT'])(
    'returns true for %s',
    (type) => expect(isValidDocumentType(type)).toBe(true),
  );

  it.each(['UNKNOWN', 'tax_cert', '', 'OTHER'])(
    'returns false for %s',
    (type) => expect(isValidDocumentType(type)).toBe(false),
  );
});

// ── uploadDocument ────────────────────────────────────────────────────────────

describe('uploadDocument', () => {
  const input = { document_type: 'TAX_CERT', document_url: 'https://storage/doc' };

  it('creates document and appends audit log on success', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    const doc = makeDocument();
    mockDoc.createDocument.mockResolvedValue(doc);

    const result = await uploadDocument('sup-1', input, 'u1', 'corr-1');

    expect(result).toBe(doc);
    expect(mockDoc.createDocument).toHaveBeenCalledWith({
      supplier_id: 'sup-1',
      document_type: 'TAX_CERT',
      document_url: 'https://storage/doc',
      expiry_date: null,
    });
    expect(mockAudit.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: 'DOCUMENT_UPLOADED' }),
    );
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSup.getSupplierById.mockResolvedValue(null);

    await expect(uploadDocument('missing', input, 'u1', 'corr-1')).rejects.toBeInstanceOf(NotFoundError);
    expect(mockDoc.createDocument).not.toHaveBeenCalled();
  });
});

// ── getDocuments ──────────────────────────────────────────────────────────────

describe('getDocuments', () => {
  it('returns documents for an existing supplier', async () => {
    mockSup.getSupplierById.mockResolvedValue(makeSupplier());
    const docs = [makeDocument()];
    mockDoc.getDocumentsBySupplier.mockResolvedValue(docs);

    await expect(getDocuments('sup-1')).resolves.toBe(docs);
  });

  it('throws NotFoundError when supplier does not exist', async () => {
    mockSup.getSupplierById.mockResolvedValue(null);

    await expect(getDocuments('missing')).rejects.toBeInstanceOf(NotFoundError);
  });
});

// ── verifyDocument ────────────────────────────────────────────────────────────

describe('verifyDocument', () => {
  it('verifies a document and appends audit log', async () => {
    const unverified = makeDocument({ is_verified: false });
    const verified = makeDocument({ is_verified: true, verified_by: 'admin-1', verified_at: new Date() });
    mockDoc.getDocumentById.mockResolvedValue(unverified);
    mockDoc.verifyDocument.mockResolvedValue(verified);

    const result = await verifyDocument('sup-1', 'doc-1', 'admin-1', 'corr-1');

    expect(result).toBe(verified);
    expect(mockAudit.appendAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ action: 'DOCUMENT_VERIFIED' }),
    );
  });

  it('is idempotent — returns existing document when already verified', async () => {
    const alreadyVerified = makeDocument({ is_verified: true });
    mockDoc.getDocumentById.mockResolvedValue(alreadyVerified);

    const result = await verifyDocument('sup-1', 'doc-1', 'admin-1', 'corr-1');

    expect(result).toBe(alreadyVerified);
    expect(mockDoc.verifyDocument).not.toHaveBeenCalled();
    expect(mockAudit.appendAuditLog).not.toHaveBeenCalled();
  });

  it('throws DOCUMENT_ALREADY_VERIFIED on a concurrent verification race', async () => {
    mockDoc.getDocumentById.mockResolvedValue(makeDocument({ is_verified: false }));
    mockDoc.verifyDocument.mockResolvedValue(null); // model returns null → race condition

    await expect(verifyDocument('sup-1', 'doc-1', 'admin-1', 'corr-1')).rejects.toMatchObject({
      statusCode: 409,
      code: 'DOCUMENT_ALREADY_VERIFIED',
    });
  });

  it('throws NotFoundError when document does not exist', async () => {
    mockDoc.getDocumentById.mockResolvedValue(null);

    await expect(verifyDocument('sup-1', 'doc-1', 'admin-1', 'corr-1')).rejects.toBeInstanceOf(NotFoundError);
  });

  it('throws ForbiddenError when document belongs to a different supplier', async () => {
    const doc = makeDocument({ supplier_id: 'other-supplier' });
    mockDoc.getDocumentById.mockResolvedValue(doc);

    await expect(verifyDocument('sup-1', 'doc-1', 'admin-1', 'corr-1')).rejects.toMatchObject({
      statusCode: 403,
      code: 'UNAUTHORIZED_ACCESS',
    });
    expect(mockDoc.verifyDocument).not.toHaveBeenCalled();
  });
});

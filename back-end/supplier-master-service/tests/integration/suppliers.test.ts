/**
 * Integration tests: full HTTP stack via supertest.
 * The DB model layer is mocked — these tests verify middleware wiring,
 * auth enforcement, request validation, and response shapes end-to-end.
 */
import request from 'supertest';
import { generateKeyPairSync } from 'crypto';
import jwt from 'jsonwebtoken';

// Generate a real RSA key pair before config is loaded
const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
process.env['JWT_PUBLIC_KEY'] = publicKey.export({ type: 'spki', format: 'pem' }) as string;

// Mock the DB layer before importing the app
jest.mock('../../src/models/supplierModel');
jest.mock('../../src/models/documentModel');
jest.mock('../../src/models/bankingModel');
jest.mock('../../src/models/categoryModel');
jest.mock('../../src/models/auditModel');
// Also mock prom-client metrics to avoid duplicate-metric errors across test files
jest.mock('../../src/utils/metrics', () => ({
  register: { contentType: 'text/plain', metrics: jest.fn().mockResolvedValue('') },
  httpRequestsTotal: { inc: jest.fn() },
  httpRequestDurationSeconds: { observe: jest.fn() },
  eligibilityChecksTotal: { inc: jest.fn() },
  eligibilityCheckDurationSeconds: { observe: jest.fn() },
  suppliersByStatus: { set: jest.fn() },
  complianceDocumentsExpiringSoon: { set: jest.fn() },
}));

import * as supplierModel from '../../src/models/supplierModel';
import * as auditModel from '../../src/models/auditModel';
import { createApp } from '../../src/app';
import type { SupplierRow } from '../../src/models/supplierModel';

const mockSupplier = supplierModel as jest.Mocked<typeof supplierModel>;
const mockAudit = auditModel as jest.Mocked<typeof auditModel>;

const ISSUER = 'https://auth.procurement.internal';
const privateKeyPem = privateKey.export({ type: 'pkcs8', format: 'pem' }) as string;

function signToken(payload: object, opts: jwt.SignOptions = {}) {
  return jwt.sign(payload, privateKeyPem, {
    algorithm: 'RS256', issuer: ISSUER, expiresIn: '1h', ...opts,
  });
}

const adminToken = signToken({ sub: 'admin-1', roles: ['admin'], supplier_id: null, email: 'admin@test.com' });
const buyerToken = signToken({ sub: 'buyer-1', roles: ['buyer'], supplier_id: null, email: 'buyer@test.com' });
const supplierToken = signToken({ sub: 'sup-user-1', roles: ['supplier'], supplier_id: 'sup-uuid-1', email: 'sup@test.com' });

function makeSupplier(overrides: Partial<SupplierRow> = {}): SupplierRow {
  return {
    supplier_id: 'sup-uuid-1', legal_name: 'Acme Corp', trading_name: null,
    tax_id: 'TAX-001', country_of_registration: 'US', primary_contact_email: 'acme@example.com',
    primary_contact_name: 'Alice', website_url: null, status: 'PENDING',
    created_by: 'admin-1', created_at: new Date('2024-01-01'), updated_at: new Date('2024-01-01'),
    ...overrides,
  };
}

let app: ReturnType<typeof createApp>;

beforeAll(() => {
  app = createApp();
});

beforeEach(() => {
  jest.clearAllMocks();
  mockAudit.appendAuditLog.mockResolvedValue(undefined);
});

// ── Health endpoints ──────────────────────────────────────────────────────────

describe('GET /health/live', () => {
  it('returns 200 without auth', async () => {
    const res = await request(app).get('/health/live');
    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({ status: 'alive' });
  });
});

// ── Auth enforcement ──────────────────────────────────────────────────────────

describe('Auth enforcement on protected routes', () => {
  it('returns 401 when Authorization header is missing', async () => {
    const res = await request(app).get('/api/v1/suppliers');
    expect(res.status).toBe(401);
    expect(res.body.error.code).toBe('MISSING_TOKEN');
  });

  it('returns 401 for an expired token', async () => {
    const expiredToken = signToken({ sub: 'u1', roles: ['admin'] }, { expiresIn: -1 });
    const res = await request(app)
      .get('/api/v1/suppliers')
      .set('Authorization', `Bearer ${expiredToken}`);
    expect(res.status).toBe(401);
    expect(res.body.error.code).toBe('TOKEN_EXPIRED');
  });

  it('returns 403 when role is insufficient (supplier trying to list all)', async () => {
    mockSupplier.listSuppliers.mockResolvedValue({ suppliers: [], total: 0 });
    const res = await request(app)
      .get('/api/v1/suppliers')
      .set('Authorization', `Bearer ${supplierToken}`);
    expect(res.status).toBe(403);
    expect(res.body.error.code).toBe('INSUFFICIENT_PRIVILEGES');
  });
});

// ── POST /api/v1/suppliers ────────────────────────────────────────────────────

describe('POST /api/v1/suppliers', () => {
  const validBody = {
    legal_name: 'Acme Corp',
    tax_id: 'TAX-001',
    country_of_registration: 'US',
    primary_contact_email: 'acme@example.com',
    primary_contact_name: 'Alice',
  };

  it('returns 201 with supplier data on success', async () => {
    mockSupplier.getSupplierByTaxId.mockResolvedValue(null);
    mockSupplier.getSupplierByEmail.mockResolvedValue(null);
    mockSupplier.createSupplier.mockResolvedValue(makeSupplier());

    const res = await request(app)
      .post('/api/v1/suppliers')
      .set('Authorization', `Bearer ${adminToken}`)
      .send(validBody);

    expect(res.status).toBe(201);
    expect(res.body.data).toMatchObject({ supplier_id: 'sup-uuid-1', status: 'PENDING' });
    expect(res.body.meta).toHaveProperty('correlation_id');
  });

  it('returns 400 when required fields are missing', async () => {
    const res = await request(app)
      .post('/api/v1/suppliers')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({ legal_name: 'Acme' }); // missing tax_id, email, etc.

    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 409 DUPLICATE_TAX_ID when tax_id already exists', async () => {
    mockSupplier.getSupplierByTaxId.mockResolvedValue(makeSupplier());
    mockSupplier.getSupplierByEmail.mockResolvedValue(null);

    const res = await request(app)
      .post('/api/v1/suppliers')
      .set('Authorization', `Bearer ${adminToken}`)
      .send(validBody);

    expect(res.status).toBe(409);
    expect(res.body.error.code).toBe('DUPLICATE_TAX_ID');
  });
});

// ── GET /api/v1/suppliers ─────────────────────────────────────────────────────

describe('GET /api/v1/suppliers', () => {
  it('returns 200 with paginated list for admin', async () => {
    mockSupplier.listSuppliers.mockResolvedValue({ suppliers: [makeSupplier()], total: 1 });

    const res = await request(app)
      .get('/api/v1/suppliers?page=1&page_size=10')
      .set('Authorization', `Bearer ${adminToken}`);

    expect(res.status).toBe(200);
    expect(res.body.data).toHaveLength(1);
    expect(res.body.pagination).toMatchObject({ page: 1, total_items: 1 });
  });

  it('returns 200 for buyer role', async () => {
    mockSupplier.listSuppliers.mockResolvedValue({ suppliers: [], total: 0 });

    const res = await request(app)
      .get('/api/v1/suppliers')
      .set('Authorization', `Bearer ${buyerToken}`);

    expect(res.status).toBe(200);
  });
});

// ── GET /api/v1/suppliers/:id ─────────────────────────────────────────────────

describe('GET /api/v1/suppliers/:id', () => {
  it('returns 200 for admin fetching any supplier', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier());

    const res = await request(app)
      .get('/api/v1/suppliers/sup-uuid-1')
      .set('Authorization', `Bearer ${adminToken}`);

    expect(res.status).toBe(200);
    expect(res.body.data.supplier_id).toBe('sup-uuid-1');
  });

  it('returns 200 for supplier fetching own profile', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier());

    const res = await request(app)
      .get('/api/v1/suppliers/sup-uuid-1')
      .set('Authorization', `Bearer ${supplierToken}`);

    expect(res.status).toBe(200);
  });

  it('returns 403 when supplier tries to access another supplier profile', async () => {
    const res = await request(app)
      .get('/api/v1/suppliers/other-supplier-id')
      .set('Authorization', `Bearer ${supplierToken}`);

    expect(res.status).toBe(403);
    expect(res.body.error.code).toBe('UNAUTHORIZED_ACCESS');
  });

  it('returns 404 when supplier does not exist', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(null);

    const res = await request(app)
      .get('/api/v1/suppliers/missing-id')
      .set('Authorization', `Bearer ${adminToken}`);

    expect(res.status).toBe(404);
    expect(res.body.error.code).toBe('NOT_FOUND');
  });
});

// ── PATCH /api/v1/suppliers/:id/status ───────────────────────────────────────

describe('PATCH /api/v1/suppliers/:id/status', () => {
  it('returns 200 when admin transitions status', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier({ status: 'PENDING' }));
    mockSupplier.updateSupplierStatus.mockResolvedValue(makeSupplier({ status: 'UNDER_REVIEW' }));

    const res = await request(app)
      .patch('/api/v1/suppliers/sup-uuid-1/status')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({ new_status: 'UNDER_REVIEW' });

    expect(res.status).toBe(200);
    expect(res.body.data.status).toBe('UNDER_REVIEW');
  });

  it('returns 400 when new_status is missing', async () => {
    const res = await request(app)
      .patch('/api/v1/suppliers/sup-uuid-1/status')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({});

    expect(res.status).toBe(400);
    expect(res.body.error.code).toBe('VALIDATION_ERROR');
  });

  it('returns 400 when new_status is not a valid status value', async () => {
    const res = await request(app)
      .patch('/api/v1/suppliers/sup-uuid-1/status')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({ new_status: 'INVALID_STATUS' });

    expect(res.status).toBe(400);
  });

  it('returns 422 for an invalid state machine transition', async () => {
    mockSupplier.getSupplierById.mockResolvedValue(makeSupplier({ status: 'PENDING' }));

    const res = await request(app)
      .patch('/api/v1/suppliers/sup-uuid-1/status')
      .set('Authorization', `Bearer ${adminToken}`)
      .send({ new_status: 'APPROVED' }); // PENDING → APPROVED is not allowed

    expect(res.status).toBe(422);
    expect(res.body.error.code).toBe('INVALID_STATUS_TRANSITION');
  });

  it('returns 403 when non-admin tries to change status', async () => {
    const res = await request(app)
      .patch('/api/v1/suppliers/sup-uuid-1/status')
      .set('Authorization', `Bearer ${supplierToken}`)
      .send({ new_status: 'UNDER_REVIEW' });

    expect(res.status).toBe(403);
  });
});

// ── Correlation ID propagation ────────────────────────────────────────────────

describe('X-Correlation-ID header', () => {
  it('echoes a provided correlation ID in the response header', async () => {
    const res = await request(app)
      .get('/health/live')
      .set('X-Correlation-ID', 'my-trace-123');

    expect(res.headers['x-correlation-id']).toBe('my-trace-123');
  });

  it('generates a correlation ID when none is provided', async () => {
    const res = await request(app).get('/health/live');
    expect(res.headers['x-correlation-id']).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/,
    );
  });
});

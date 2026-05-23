import { Request, Response, NextFunction } from 'express';
import { requireRoles, requireOwnSupplier, requireInternalApiKey } from '../../../src/middleware/authorization';
import type { JwtUser } from '../../../src/middleware/auth';

function makeReq(overrides: Partial<Request> = {}): Request {
  return { headers: {}, params: {}, ...overrides } as unknown as Request;
}
const res = {} as Response;

function userWith(roles: string[], supplier_id: string | null = null): JwtUser {
  return { sub: 'u1', roles, supplier_id, email: 'u@test.com' };
}

describe('requireRoles', () => {
  it('calls next() when user has a matching role', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ user: userWith(['admin']) } as Partial<Request>);
    requireRoles('admin', 'buyer')(req, res, next);
    expect(next).toHaveBeenCalledWith();
  });

  it('calls next(ForbiddenError) when user lacks all specified roles', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ user: userWith(['supplier']) } as Partial<Request>);
    requireRoles('admin', 'buyer')(req, res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'INSUFFICIENT_PRIVILEGES' }),
    );
  });

  it('calls next(UnauthorizedError) when req.user is missing', () => {
    const next = jest.fn() as NextFunction;
    requireRoles('admin')(makeReq(), res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'MISSING_TOKEN' }),
    );
  });
});

describe('requireOwnSupplier', () => {
  it('passes admin through without checking supplier_id', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ user: userWith(['admin']), params: { id: 'any-id' } } as Partial<Request>);
    requireOwnSupplier()(req, res, next);
    expect(next).toHaveBeenCalledWith();
  });

  it('passes buyer through without checking supplier_id', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ user: userWith(['buyer']), params: { id: 'any-id' } } as Partial<Request>);
    requireOwnSupplier()(req, res, next);
    expect(next).toHaveBeenCalledWith();
  });

  it('passes supplier when JWT supplier_id matches route :id', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({
      user: userWith(['supplier'], 'sup-abc'),
      params: { id: 'sup-abc' },
    } as Partial<Request>);
    requireOwnSupplier()(req, res, next);
    expect(next).toHaveBeenCalledWith();
  });

  it('calls next(ForbiddenError) when supplier_id does not match route :id', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({
      user: userWith(['supplier'], 'sup-abc'),
      params: { id: 'sup-xyz' },
    } as Partial<Request>);
    requireOwnSupplier()(req, res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'UNAUTHORIZED_ACCESS' }),
    );
  });

  it('calls next(ForbiddenError) when supplier role has null supplier_id', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({
      user: userWith(['supplier'], null),
      params: { id: 'sup-abc' },
    } as Partial<Request>);
    requireOwnSupplier()(req, res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'UNAUTHORIZED_ACCESS' }),
    );
  });

  it('calls next(UnauthorizedError) when req.user is missing', () => {
    const next = jest.fn() as NextFunction;
    requireOwnSupplier()(makeReq(), res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'MISSING_TOKEN' }),
    );
  });
});

describe('requireInternalApiKey', () => {
  const VALID_KEY = 'a'.repeat(64); // matches setup.ts INTERNAL_API_KEY

  it('calls next() for the correct API key', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ headers: { 'x-internal-api-key': VALID_KEY } } as Partial<Request>);
    requireInternalApiKey()(req, res, next);
    expect(next).toHaveBeenCalledWith();
  });

  it('calls next(ForbiddenError MISSING_INTERNAL_KEY) when header is absent', () => {
    const next = jest.fn() as NextFunction;
    requireInternalApiKey()(makeReq(), res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'MISSING_INTERNAL_KEY' }),
    );
  });

  it('calls next(ForbiddenError INVALID_INTERNAL_KEY) when key is wrong', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ headers: { 'x-internal-api-key': 'wrong-key' } } as Partial<Request>);
    requireInternalApiKey()(req, res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'INVALID_INTERNAL_KEY' }),
    );
  });

  it('rejects even when key differs only in length (no timing oracle)', () => {
    const next = jest.fn() as NextFunction;
    const req = makeReq({ headers: { 'x-internal-api-key': VALID_KEY + 'x' } } as Partial<Request>);
    requireInternalApiKey()(req, res, next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 403, code: 'INVALID_INTERNAL_KEY' }),
    );
  });
});

import { generateKeyPairSync } from 'crypto';
import { Request, Response, NextFunction } from 'express';
import jwt from 'jsonwebtoken';

// Generate a real RSA key pair for signing test tokens
const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
const publicKeyPem = publicKey.export({ type: 'spki', format: 'pem' }) as string;
const privateKeyPem = privateKey.export({ type: 'pkcs8', format: 'pem' }) as string;

// Override the public key before config is loaded
process.env['JWT_PUBLIC_KEY'] = publicKeyPem;

import { authenticate } from '../../../src/middleware/auth';

const ISSUER = 'https://auth.procurement.internal';

function signToken(payload: object, options: jwt.SignOptions = {}): string {
  return jwt.sign(payload, privateKeyPem, {
    algorithm: 'RS256',
    issuer: ISSUER,
    expiresIn: '1h',
    ...options,
  });
}

function makeReq(authHeader?: string): Request {
  return {
    headers: authHeader ? { authorization: authHeader } : {},
  } as unknown as Request;
}

function makeRes(): Response {
  return {} as Response;
}

describe('authenticate middleware', () => {
  it('calls next(UnauthorizedError) when Authorization header is missing', () => {
    const next = jest.fn() as NextFunction;
    authenticate(makeReq(), makeRes(), next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'MISSING_TOKEN' }),
    );
  });

  it('calls next(UnauthorizedError) when header does not start with Bearer', () => {
    const next = jest.fn() as NextFunction;
    authenticate(makeReq('Basic abc123'), makeRes(), next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'MISSING_TOKEN' }),
    );
  });

  it('sets req.user and calls next() for a valid token', () => {
    const payload = {
      sub: 'user-123',
      roles: ['admin'],
      supplier_id: null,
      tenantId: 'tenant-abc',
      email: 'admin@example.com',
    };
    const token = signToken(payload);
    const req = makeReq(`Bearer ${token}`);
    const next = jest.fn() as NextFunction;

    authenticate(req, makeRes(), next);

    expect(next).toHaveBeenCalledWith(); // called with no args
    expect((req as Request & { user: unknown }).user).toMatchObject({
      sub: 'user-123',
      roles: ['admin'],
      supplier_id: null,
      tenantId: 'tenant-abc',
      email: 'admin@example.com',
    });
  });

  it('calls next(TOKEN_EXPIRED) for an expired token', () => {
    const token = signToken({ sub: 'u1', roles: [] }, { expiresIn: -1 });
    const next = jest.fn() as NextFunction;
    authenticate(makeReq(`Bearer ${token}`), makeRes(), next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'TOKEN_EXPIRED' }),
    );
  });

  it('calls next(INVALID_TOKEN) for a tampered token', () => {
    const token = signToken({ sub: 'u1', roles: [] });
    const tampered = token.slice(0, -5) + 'XXXXX';
    const next = jest.fn() as NextFunction;
    authenticate(makeReq(`Bearer ${tampered}`), makeRes(), next);
    expect(next).toHaveBeenCalledWith(
      expect.objectContaining({ statusCode: 401, code: 'INVALID_TOKEN' }),
    );
  });

  it('defaults roles to [] when claim is missing', () => {
    const token = signToken({ sub: 'u1' });
    const req = makeReq(`Bearer ${token}`);
    const next = jest.fn() as NextFunction;
    authenticate(req, makeRes(), next);
    expect(next).toHaveBeenCalledWith();
    expect((req as Request & { user: { roles: string[] } }).user?.roles).toEqual([]);
  });
});

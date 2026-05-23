import { Request, Response, NextFunction, RequestHandler } from 'express';
import { createHmac, timingSafeEqual } from 'crypto';
import { config } from '../config/config';
import { ForbiddenError, UnauthorizedError } from '../utils/errors';

// Zero-filled key used purely for length-normalisation via HMAC before timingSafeEqual.
// This is not a security key — its purpose is to produce equal-length digests so
// timingSafeEqual never throws and does not leak key length via exception timing.
const HMAC_NORM_KEY = Buffer.alloc(32);

function safeKeyCompare(provided: string, expected: string): boolean {
  const digest = (s: string) => createHmac('sha256', HMAC_NORM_KEY).update(s).digest();
  return timingSafeEqual(digest(provided), digest(expected));
}

export function requireRoles(...roles: string[]): RequestHandler {
  return (req: Request, _res: Response, next: NextFunction): void => {
    if (!req.user) {
      next(new UnauthorizedError('MISSING_TOKEN', 'Authentication required'));
      return;
    }
    const hasRole = roles.some((role) => req.user!.roles.includes(role));
    if (!hasRole) {
      next(
        new ForbiddenError(
          'INSUFFICIENT_PRIVILEGES',
          `This action requires one of the following roles: ${roles.join(', ')}`,
        ),
      );
      return;
    }
    next();
  };
}

export function requireOwnSupplier(): RequestHandler {
  return (req: Request, _res: Response, next: NextFunction): void => {
    if (!req.user) {
      next(new UnauthorizedError('MISSING_TOKEN', 'Authentication required'));
      return;
    }
    // admin and buyer are not subject to supplier scoping
    if (req.user.roles.includes('admin') || req.user.roles.includes('buyer')) {
      next();
      return;
    }
    // supplier role: JWT supplier_id must match the :id route param
    const resourceId = req.params['id'];
    if (!req.user.supplier_id || req.user.supplier_id !== resourceId) {
      next(
        new ForbiddenError(
          'UNAUTHORIZED_ACCESS',
          'You can only access your own supplier data',
        ),
      );
      return;
    }
    next();
  };
}

export function requireInternalApiKey(): RequestHandler {
  return (req: Request, _res: Response, next: NextFunction): void => {
    const providedKey = req.headers['x-internal-api-key'];
    if (!providedKey || typeof providedKey !== 'string') {
      next(new ForbiddenError('MISSING_INTERNAL_KEY', 'X-Internal-Api-Key header is required'));
      return;
    }
    if (!safeKeyCompare(providedKey, config.internalApiKey)) {
      next(new ForbiddenError('INVALID_INTERNAL_KEY', 'Invalid internal API key'));
      return;
    }
    next();
  };
}

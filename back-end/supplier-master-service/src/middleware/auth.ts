import { Request, Response, NextFunction } from 'express';
import jwt from 'jsonwebtoken';
import { config } from '../config/config';
import { UnauthorizedError } from '../utils/errors';

export interface JwtUser {
  sub: string;
  roles: string[];
  supplier_id: string | null;
  tenantId?: string;
  email: string;
}

declare global {
  namespace Express {
    interface Request {
      user?: JwtUser;
    }
  }
}

export function authenticate(req: Request, _res: Response, next: NextFunction): void {
  const authHeader = req.headers.authorization;

  if (!authHeader?.startsWith('Bearer ')) {
    next(new UnauthorizedError('MISSING_TOKEN', 'Authorization header is required'));
    return;
  }

  const token = authHeader.slice(7);

  try {
    const decoded = jwt.verify(token, config.jwtPublicKey, {
      algorithms: ['RS256'],
      issuer: config.jwtIssuer,
    }) as Record<string, unknown>;

    req.user = {
      sub: decoded['sub'] as string,
      roles: Array.isArray(decoded['roles']) ? (decoded['roles'] as string[]) : [],
      supplier_id: (decoded['supplier_id'] as string | null) ?? null,
      tenantId: decoded['tenantId'] as string | undefined,
      email: (decoded['email'] as string) ?? '',
    };

    next();
  } catch (err) {
    if (err instanceof jwt.TokenExpiredError) {
      next(new UnauthorizedError('TOKEN_EXPIRED', 'Token has expired'));
    } else {
      next(new UnauthorizedError('INVALID_TOKEN', 'Token is invalid or malformed'));
    }
  }
}

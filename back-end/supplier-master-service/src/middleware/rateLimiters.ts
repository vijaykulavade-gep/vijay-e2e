import rateLimit from 'express-rate-limit';
import { Request, Response } from 'express';
import { config } from '../config/config';

const skip = (): boolean => !config.rateLimitEnabled;

const tokenKey = (req: Request): string => req.user?.sub ?? req.ip ?? 'unknown';

const limitHandler = (req: Request, res: Response): void => {
  res.status(429).json({
    error: {
      code: 'RATE_LIMIT_EXCEEDED',
      message: 'You have exceeded the rate limit. Please try again later.',
      retry_after: 60,
      correlation_id: req.correlationId ?? 'unknown',
      timestamp: new Date().toISOString(),
    },
  });
};

// POST /suppliers — 10 req/min per IP (pre-auth)
export const registrationLimiter = rateLimit({
  windowMs: 60_000,
  max: 10,
  standardHeaders: false,
  legacyHeaders: true,
  skip,
  handler: limitHandler,
});

// POST /suppliers/:id/documents — 20 req/min per JWT sub
export const documentUploadLimiter = rateLimit({
  windowMs: 60_000,
  max: 20,
  keyGenerator: tokenKey,
  standardHeaders: false,
  legacyHeaders: true,
  skip,
  handler: limitHandler,
});

// All other /api/v1/* routes — 100 req/min per JWT sub
export const generalLimiter = rateLimit({
  windowMs: 60_000,
  max: 100,
  keyGenerator: tokenKey,
  standardHeaders: false,
  legacyHeaders: true,
  skip,
  handler: limitHandler,
});

// GET /suppliers/:id/eligibility — 500 req/min per IP (service-to-service pool)
export const eligibilityLimiter = rateLimit({
  windowMs: 60_000,
  max: 500,
  standardHeaders: false,
  legacyHeaders: true,
  skip,
  handler: limitHandler,
});

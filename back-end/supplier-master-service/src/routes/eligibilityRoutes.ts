import { Router } from 'express';
import { authenticate } from '../middleware/auth';
import { requireInternalApiKey } from '../middleware/authorization';
import { eligibilityLimiter } from '../middleware/rateLimiters';
import * as eligibilityController from '../controllers/eligibilityController';

const router = Router({ mergeParams: true });

// GET /api/v1/suppliers/:id/eligibility — dual auth: JWT + X-Internal-Api-Key
router.get(
  '/',
  authenticate,
  eligibilityLimiter,
  requireInternalApiKey(),
  eligibilityController.check,
);

export default router;

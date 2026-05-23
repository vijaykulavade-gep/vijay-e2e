import { Router } from 'express';
import { authenticate } from '../middleware/auth';
import { requireRoles, requireOwnSupplier } from '../middleware/authorization';
import { generalLimiter } from '../middleware/rateLimiters';
import * as bankingController from '../controllers/bankingController';

const router = Router({ mergeParams: true });

// POST /api/v1/suppliers/:id/banking — admin or supplier (own profile)
router.post(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'supplier'),
  requireOwnSupplier(),
  bankingController.save,
);

// GET /api/v1/suppliers/:id/banking — admin or supplier (own profile); returns masked values
router.get(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'supplier'),
  requireOwnSupplier(),
  bankingController.get,
);

export default router;

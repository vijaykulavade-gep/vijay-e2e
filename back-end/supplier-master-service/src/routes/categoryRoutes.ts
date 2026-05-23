import { Router } from 'express';
import { authenticate } from '../middleware/auth';
import { requireRoles, requireOwnSupplier } from '../middleware/authorization';
import { generalLimiter } from '../middleware/rateLimiters';
import * as categoryController from '../controllers/categoryController';

const router = Router({ mergeParams: true });

// POST /api/v1/suppliers/:id/categories — admin or supplier (own profile)
router.post(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'supplier'),
  requireOwnSupplier(),
  categoryController.add,
);

// GET /api/v1/suppliers/:id/categories — admin and buyer
router.get(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'buyer'),
  categoryController.list,
);

// DELETE /api/v1/suppliers/:id/categories/:mappingId — admin only
router.delete(
  '/:mappingId',
  authenticate,
  generalLimiter,
  requireRoles('admin'),
  categoryController.remove,
);

export default router;

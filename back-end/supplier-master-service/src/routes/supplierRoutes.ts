import { Router } from 'express';
import { authenticate } from '../middleware/auth';
import { requireRoles, requireOwnSupplier } from '../middleware/authorization';
import { registrationLimiter, generalLimiter } from '../middleware/rateLimiters';
import * as supplierController from '../controllers/supplierController';
import documentRouter from './documentRoutes';
import categoryRouter from './categoryRoutes';
import bankingRouter from './bankingRoutes';
import eligibilityRouter from './eligibilityRoutes';

const router = Router();

// Mount sub-resource routers — mergeParams: true on each child gives them access to :id
router.use('/:id/documents', documentRouter);
router.use('/:id/categories', categoryRouter);
router.use('/:id/banking', bankingRouter);
router.use('/:id/eligibility', eligibilityRouter);

// POST /api/v1/suppliers — registration; rate-limited by IP before auth
router.post(
  '/',
  registrationLimiter,
  authenticate,
  requireRoles('admin', 'supplier'),
  supplierController.register,
);

// GET /api/v1/suppliers — list (admin, buyer only)
router.get(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'buyer'),
  supplierController.list,
);

// GET /api/v1/suppliers/:id — profile (supplier: own only)
router.get(
  '/:id',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'buyer', 'supplier'),
  requireOwnSupplier(),
  supplierController.getById,
);

// PATCH /api/v1/suppliers/:id — profile update (supplier: own only)
router.patch(
  '/:id',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'supplier'),
  requireOwnSupplier(),
  supplierController.update,
);

// PATCH /api/v1/suppliers/:id/status — status transition (admin only)
router.patch(
  '/:id/status',
  authenticate,
  generalLimiter,
  requireRoles('admin'),
  supplierController.updateStatus,
);

export default router;

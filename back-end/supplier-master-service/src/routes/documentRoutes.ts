import { Router } from 'express';
import { authenticate } from '../middleware/auth';
import { requireRoles, requireOwnSupplier } from '../middleware/authorization';
import { documentUploadLimiter, generalLimiter } from '../middleware/rateLimiters';
import * as documentController from '../controllers/documentController';

// mergeParams: true gives access to :id from the parent supplier router
const router = Router({ mergeParams: true });

// POST /api/v1/suppliers/:id/documents — supplier uploads to own profile
router.post(
  '/',
  authenticate,
  documentUploadLimiter,
  requireRoles('supplier'),
  requireOwnSupplier(),
  documentController.upload,
);

// GET /api/v1/suppliers/:id/documents — admin and buyer read documents
router.get(
  '/',
  authenticate,
  generalLimiter,
  requireRoles('admin', 'buyer'),
  documentController.list,
);

// PATCH /api/v1/suppliers/:id/documents/:docId/verify — admin verifies
router.patch(
  '/:docId/verify',
  authenticate,
  generalLimiter,
  requireRoles('admin'),
  documentController.verify,
);

export default router;

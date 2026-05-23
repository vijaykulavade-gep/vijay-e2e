import { Router } from 'express';
import * as healthController from '../controllers/healthController';

const router = Router();

// No auth, no rate limiting — health probes are always open
router.get('/live', healthController.live);
router.get('/ready', healthController.ready);

export default router;

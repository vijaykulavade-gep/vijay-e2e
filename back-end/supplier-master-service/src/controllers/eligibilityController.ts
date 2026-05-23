import { Request, Response, NextFunction } from 'express';
import * as eligibilityService from '../services/eligibilityService';

export async function check(req: Request, res: Response, next: NextFunction): Promise<void> {
  try {
    const performedBy = req.user!.email || req.user!.sub;
    const result = await eligibilityService.checkEligibility(
      req.params['id'],
      performedBy,
      req.correlationId,
    );
    // Spec-defined response: always 200, no envelope — consumed directly by Sourcing Event Service
    res.json(result);
  } catch (err) {
    next(err);
  }
}

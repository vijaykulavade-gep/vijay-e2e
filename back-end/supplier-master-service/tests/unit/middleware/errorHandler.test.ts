import { Request, Response, NextFunction } from 'express';
import { errorHandler } from '../../../src/middleware/errorHandler';
import { AppError, NotFoundError, ValidationError } from '../../../src/utils/errors';

function makeReq(correlationId = 'test-corr-id'): Request {
  return { correlationId, path: '/test', method: 'GET' } as unknown as Request;
}

function makeRes(): { status: jest.Mock; json: jest.Mock; set: jest.Mock } {
  const res = { status: jest.fn(), json: jest.fn(), set: jest.fn() };
  res.status.mockReturnValue(res);
  return res;
}

const next: NextFunction = jest.fn();

describe('errorHandler', () => {
  it('returns correct status and body for AppError', () => {
    const res = makeRes();
    const err = new NotFoundError('Supplier not found');

    errorHandler(err, makeReq(), res as unknown as Response, next);

    expect(res.status).toHaveBeenCalledWith(404);
    expect(res.json).toHaveBeenCalledWith(
      expect.objectContaining({
        error: expect.objectContaining({
          code: 'NOT_FOUND',
          message: 'Supplier not found',
        }),
      }),
    );
  });

  it('includes details array in the response for ValidationError', () => {
    const res = makeRes();
    const err = new ValidationError('Bad input', ['field: name is required']);

    errorHandler(err, makeReq(), res as unknown as Response, next);

    expect(res.status).toHaveBeenCalledWith(400);
    const body = res.json.mock.calls[0][0] as { error: { details: string[] } };
    expect(body.error.details).toContain('field: name is required');
  });

  it('includes correlation_id from req.correlationId in the error body', () => {
    const res = makeRes();
    errorHandler(new NotFoundError('x'), makeReq('corr-999'), res as unknown as Response, next);

    const body = res.json.mock.calls[0][0] as { error: { correlation_id: string } };
    expect(body.error.correlation_id).toBe('corr-999');
  });

  it('returns 500 INTERNAL_SERVER_ERROR for unknown errors without leaking detail', () => {
    const res = makeRes();
    const err = new Error('something internal exploded');

    errorHandler(err, makeReq(), res as unknown as Response, next);

    expect(res.status).toHaveBeenCalledWith(500);
    const body = res.json.mock.calls[0][0] as { error: { code: string; message: string } };
    expect(body.error.code).toBe('INTERNAL_SERVER_ERROR');
    expect(body.error.message).toBe('An unexpected error occurred');
    // Internal message must not be leaked
    expect(JSON.stringify(body)).not.toContain('internal exploded');
  });

  it('uses "unknown" as fallback correlation_id when req.correlationId is absent', () => {
    const res = makeRes();
    const req = { path: '/x', method: 'GET' } as unknown as Request;
    errorHandler(new AppError(500, 'ERR', 'boom'), req, res as unknown as Response, next);

    const body = res.json.mock.calls[0][0] as { error: { correlation_id: string } };
    expect(body.error.correlation_id).toBe('unknown');
  });
});

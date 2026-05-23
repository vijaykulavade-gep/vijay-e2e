import {
  AppError,
  NotFoundError,
  ConflictError,
  ForbiddenError,
  UnauthorizedError,
  UnprocessableError,
  ValidationError,
} from '../../../src/utils/errors';

describe('error classes', () => {
  it('AppError extends Error and carries statusCode/code/details', () => {
    const err = new AppError(418, 'IM_A_TEAPOT', 'Short and stout', ['detail1']);
    expect(err).toBeInstanceOf(Error);
    expect(err).toBeInstanceOf(AppError);
    expect(err.statusCode).toBe(418);
    expect(err.code).toBe('IM_A_TEAPOT');
    expect(err.message).toBe('Short and stout');
    expect(err.details).toEqual(['detail1']);
  });

  it('AppError defaults details to empty array', () => {
    const err = new AppError(500, 'ERR', 'oops');
    expect(err.details).toEqual([]);
  });

  it('NotFoundError has statusCode 404 and code NOT_FOUND', () => {
    const err = new NotFoundError('thing not found');
    expect(err.statusCode).toBe(404);
    expect(err.code).toBe('NOT_FOUND');
    expect(err.message).toBe('thing not found');
    expect(err).toBeInstanceOf(AppError);
  });

  it('ConflictError has statusCode 409 and code CONFLICT', () => {
    const err = new ConflictError('already exists');
    expect(err.statusCode).toBe(409);
    expect(err.code).toBe('CONFLICT');
  });

  it('ForbiddenError has statusCode 403 with a custom code', () => {
    const err = new ForbiddenError('INSUFFICIENT_PRIVILEGES', 'not allowed');
    expect(err.statusCode).toBe(403);
    expect(err.code).toBe('INSUFFICIENT_PRIVILEGES');
  });

  it('UnauthorizedError has statusCode 401 with a custom code', () => {
    const err = new UnauthorizedError('TOKEN_EXPIRED', 'token is expired');
    expect(err.statusCode).toBe(401);
    expect(err.code).toBe('TOKEN_EXPIRED');
  });

  it('UnprocessableError has statusCode 422 with a custom code', () => {
    const err = new UnprocessableError('INVALID_STATUS_TRANSITION', 'bad transition');
    expect(err.statusCode).toBe(422);
    expect(err.code).toBe('INVALID_STATUS_TRANSITION');
  });

  it('ValidationError has statusCode 400 and code VALIDATION_ERROR', () => {
    const err = new ValidationError('field is required', ['field: name']);
    expect(err.statusCode).toBe(400);
    expect(err.code).toBe('VALIDATION_ERROR');
    expect(err.details).toEqual(['field: name']);
  });

  it('each error class has the correct name set', () => {
    expect(new NotFoundError('x').name).toBe('NotFoundError');
    expect(new ConflictError('x').name).toBe('ConflictError');
    expect(new ForbiddenError('C', 'x').name).toBe('ForbiddenError');
    expect(new UnauthorizedError('C', 'x').name).toBe('UnauthorizedError');
    expect(new UnprocessableError('C', 'x').name).toBe('UnprocessableError');
    expect(new ValidationError('x').name).toBe('ValidationError');
  });
});

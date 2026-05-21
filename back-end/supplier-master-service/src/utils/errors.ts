export class AppError extends Error {
  constructor(
    public readonly statusCode: number,
    public readonly code: string,
    message: string,
    public readonly details: string[] = [],
  ) {
    super(message);
    this.name = this.constructor.name;
    Error.captureStackTrace(this, this.constructor);
  }
}

export class NotFoundError extends AppError {
  constructor(message: string, details: string[] = []) {
    super(404, 'NOT_FOUND', message, details);
  }
}

export class ConflictError extends AppError {
  constructor(message: string, details: string[] = []) {
    super(409, 'CONFLICT', message, details);
  }
}

export class ForbiddenError extends AppError {
  constructor(code: string, message: string, details: string[] = []) {
    super(403, code, message, details);
  }
}

export class UnauthorizedError extends AppError {
  constructor(code: string, message: string, details: string[] = []) {
    super(401, code, message, details);
  }
}

export class UnprocessableError extends AppError {
  constructor(code: string, message: string, details: string[] = []) {
    super(422, code, message, details);
  }
}

export class ValidationError extends AppError {
  constructor(message: string, details: string[] = []) {
    super(400, 'VALIDATION_ERROR', message, details);
  }
}

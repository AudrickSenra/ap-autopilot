import { ZodError } from 'zod';
import { AppError } from '../errors.js';

export function notFoundHandler(req, res) {
  res.status(404).json({
    error: {
      code: 'ROUTE_NOT_FOUND',
      message: `Route ${req.method} ${req.path} was not found.`,
    },
    request_id: req.id,
  });
}

function formatZodIssues(error) {
  return error.issues.map((issue) => ({
    path: issue.path.map(String).join('.'),
    code: issue.code,
    message: issue.message,
  }));
}

function isZodError(error) {
  return error instanceof ZodError || (error?.name === 'ZodError' && Array.isArray(error.issues));
}

export function errorHandler({ logger }) {
  return function errorHandlerMiddleware(err, req, res, next) {
    if (res.headersSent) {
      next(err);
      return;
    }

    let status = 500;
    let code = 'INTERNAL_ERROR';
    let message = 'An unexpected error occurred.';
    let details;

    if (err instanceof AppError) {
      status = err.status;
      code = err.code;
      message = err.message;
      details = err.details;
    } else if (isZodError(err)) {
      status = 422;
      code = 'VALIDATION_ERROR';
      message = 'Request validation failed.';
      details = formatZodIssues(err);
    } else if (err?.type === 'entity.parse.failed') {
      status = 400;
      code = 'INVALID_JSON';
      message = 'Request body contains invalid JSON.';
    } else if (err?.type === 'entity.too.large') {
      status = 413;
      code = 'PAYLOAD_TOO_LARGE';
      message = 'Request body exceeds the allowed size.';
    } else {
      logger.error({ request_id: req.id, err }, 'unhandled error');
    }

    const body = {
      error: { code, message },
      request_id: req.id,
    };
    if (details !== undefined) body.error.details = details;

    res.status(status).json(body);
  };
}

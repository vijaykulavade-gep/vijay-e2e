import pino from 'pino';
import { config } from '../config/config';

export const logger = pino({
  level: config.logLevel,
  base: {
    service: 'supplier-master-service',
  },
  timestamp: pino.stdTimeFunctions.isoTime,
  formatters: {
    level(label) {
      return { level: label };
    },
  },
  redact: {
    paths: [
      'req.headers.authorization',
      'req.headers["x-internal-api-key"]',
      'body.account_number',
      'body.routing_number',
      'body.iban',
      'body.swift_bic',
    ],
    censor: '[REDACTED]',
  },
});

import { config as dotenvConfig } from 'dotenv';

dotenvConfig();

const requiredVars = [
  'DATABASE_URL',
  'JWT_PUBLIC_KEY',
  'JWT_ISSUER',
  'INTERNAL_API_KEY',
  'BANKING_ENCRYPTION_KEY',
] as const;

for (const varName of requiredVars) {
  if (!process.env[varName]) {
    throw new Error(`Missing required environment variable: ${varName}`);
  }
}

export const config = {
  port: parseInt(process.env['PORT'] ?? '3000', 10),
  nodeEnv: process.env['NODE_ENV'] ?? 'production',
  databaseUrl: process.env['DATABASE_URL'] as string,
  jwtPublicKey: (process.env['JWT_PUBLIC_KEY'] as string).replace(/\\n/g, '\n'),
  jwtIssuer: process.env['JWT_ISSUER'] as string,
  internalApiKey: process.env['INTERNAL_API_KEY'] as string,
  bankingEncryptionKey: process.env['BANKING_ENCRYPTION_KEY'] as string,
  logLevel: (process.env['LOG_LEVEL'] ?? 'info').toLowerCase(),
  corsAllowedOrigins: (process.env['CORS_ALLOWED_ORIGINS'] ?? '').split(',').filter(Boolean),
  maxConnections: parseInt(process.env['MAX_CONNECTIONS'] ?? '10', 10),
  requestTimeout: parseInt(process.env['REQUEST_TIMEOUT'] ?? '30', 10),
  enableMetrics: process.env['ENABLE_METRICS'] !== 'false',
  documentUrlTtl: parseInt(process.env['DOCUMENT_URL_TTL'] ?? '900', 10),
  rateLimitEnabled: process.env['RATE_LIMIT_ENABLED'] !== 'false',
  rateLimitStorage: process.env['RATE_LIMIT_STORAGE'] ?? 'memory',
  redisUrl: process.env['REDIS_URL'],
} as const;

import express, { Request, Response } from 'express';
import cors from 'cors';
import pinoHttp from 'pino-http';
import swaggerUi from 'swagger-ui-express';

import { config } from './config/config';
import { correlationId } from './middleware/correlationId';
import { errorHandler } from './middleware/errorHandler';
import { register, httpRequestsTotal, httpRequestDurationSeconds } from './utils/metrics';
import { logger } from './utils/logger';
import { openApiSpec } from './openapi';

import healthRouter from './routes/healthRoutes';
import supplierRouter from './routes/supplierRoutes';

export function createApp() {
  const app = express();

  // 1. Correlation ID — must be first
  app.use(correlationId);

  // 2. Structured HTTP logging — skip health and metrics probes
  app.use(
    pinoHttp({
      logger,
      genReqId: (req) => (req as Request).correlationId ?? 'unknown',
      autoLogging: {
        ignore: (req) => {
          const path = req.url ?? '';
          return path.startsWith('/health') || path === '/metrics';
        },
      },
    }),
  );

  // 3. CORS
  app.use(
    cors({
      origin: config.corsAllowedOrigins,
      methods: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'],
      allowedHeaders: [
        'Content-Type',
        'Authorization',
        'X-Internal-Api-Key',
        'X-Correlation-ID',
      ],
      exposedHeaders: ['X-Correlation-ID', 'X-RateLimit-Limit', 'X-RateLimit-Remaining'],
      credentials: true,
    }),
  );

  // 4. JSON body parsing
  app.use(express.json());

  // 5. HTTP metrics instrumentation
  app.use((req: Request, res: Response, next) => {
    const start = process.hrtime.bigint();
    res.on('finish', () => {
      const route = (req.route?.path as string | undefined) ?? req.path;
      const path = req.baseUrl ? `${req.baseUrl}${route}` : route;
      const labels = { method: req.method, path };
      httpRequestsTotal.inc({ ...labels, status_code: String(res.statusCode) });
      const durationSec = Number(process.hrtime.bigint() - start) / 1e9;
      httpRequestDurationSeconds.observe(labels, durationSec);
    });
    next();
  });

  // 6. Health — no auth, no rate limiting
  app.use('/health', healthRouter);

  // 7. Prometheus metrics — internal only, no JWT
  if (config.enableMetrics) {
    app.get('/metrics', async (_req: Request, res: Response) => {
      res.set('Content-Type', register.contentType);
      res.end(await register.metrics());
    });
  }

  // 8. API docs — no auth
  app.use('/docs', swaggerUi.serve, swaggerUi.setup(openApiSpec));
  app.get('/openapi.json', (_req: Request, res: Response) => {
    res.json(openApiSpec);
  });

  // 9. Core API
  app.use('/api/v1/suppliers', supplierRouter);

  // 10. Global error handler — must be last
  app.use(errorHandler);

  return app;
}

import express, { Application } from 'express';

const app: Application = express();
const PORT = process.env['PORT'] ?? 3000;

// Minimal health probe — full implementation in Phase 7
app.get('/health/live', (_req, res) => {
  res.json({ status: 'alive', timestamp: new Date().toISOString() });
});

const server = app.listen(PORT, () => {
  // eslint-disable-next-line no-console
  console.log(`[supplier-master-service] listening on port ${PORT}`);
});

export { app, server };

import { Registry, Counter, Histogram, Gauge, collectDefaultMetrics } from 'prom-client';

export const register = new Registry();
register.setDefaultLabels({ service: 'supplier-master-service' });

collectDefaultMetrics({ register });

export const httpRequestsTotal = new Counter({
  name: 'http_requests_total',
  help: 'Total HTTP requests',
  labelNames: ['method', 'path', 'status_code'],
  registers: [register],
});

export const httpRequestDurationSeconds = new Histogram({
  name: 'http_request_duration_seconds',
  help: 'HTTP request latency in seconds',
  labelNames: ['method', 'path'],
  buckets: [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10],
  registers: [register],
});

export const eligibilityChecksTotal = new Counter({
  name: 'eligibility_checks_total',
  help: 'Total eligibility checks performed',
  labelNames: ['is_eligible'],
  registers: [register],
});

export const eligibilityCheckDurationSeconds = new Histogram({
  name: 'eligibility_check_duration_seconds',
  help: 'Latency of eligibility check logic in seconds',
  buckets: [0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5],
  registers: [register],
});

export const suppliersByStatus = new Gauge({
  name: 'suppliers_by_status',
  help: 'Count of suppliers grouped by status',
  labelNames: ['status'],
  registers: [register],
});

export const complianceDocumentsExpiringSoon = new Gauge({
  name: 'compliance_documents_expiring_soon',
  help: 'Count of compliance documents expiring within 30 days',
  registers: [register],
});

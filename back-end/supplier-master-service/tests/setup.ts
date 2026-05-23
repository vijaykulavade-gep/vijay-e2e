// Set required env vars before any module is imported.
// These are test-only values — never used in production.
process.env['DATABASE_URL'] = 'mssql://sa:Test1234!@localhost:1433/supplier_db';
process.env['JWT_PUBLIC_KEY'] = [
  '-----BEGIN PUBLIC KEY-----',
  'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA2a2rwplBQLF29amygykE',
  'MmYz0+Kcj3bKBp29SbEMqS0hAbZnuhBsEbguFMPDuChX8aGNRBgCFjGlbQ8Fmn+',
  'dFfkKMIGIMNBKUdqcPR6sTBFGTaT0QLzxPEJBFfJBmKKBv5a9bsVpOFP0EXAMPLE',
  'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
  'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
  'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
  'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
  'AQAB',
  '-----END PUBLIC KEY-----',
].join('\n');
process.env['JWT_ISSUER'] = 'https://auth.procurement.internal';
process.env['INTERNAL_API_KEY'] = 'a'.repeat(64);
process.env['BANKING_ENCRYPTION_KEY'] = 'a'.repeat(64); // 32 bytes as hex
process.env['PORT'] = '0';
process.env['NODE_ENV'] = 'test';
process.env['RATE_LIMIT_ENABLED'] = 'false';
process.env['ENABLE_METRICS'] = 'false';
process.env['CORS_ALLOWED_ORIGINS'] = 'http://localhost:4200';

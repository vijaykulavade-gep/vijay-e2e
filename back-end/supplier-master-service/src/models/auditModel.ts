import sql from 'mssql';
import { getPool } from '../database/connection';

export interface AuditRow {
  log_id: string;
  supplier_id: string;
  action: string;
  old_value: string | null;
  new_value: string | null;
  performed_by: string;
  performed_at: Date;
  correlation_id: string | null;
}

export interface AppendAuditLogInput {
  supplier_id: string;
  action: string;
  old_value?: unknown;
  new_value?: unknown;
  performed_by: string;
  correlation_id?: string | null;
}

export async function appendAuditLog(input: AppendAuditLogInput): Promise<void> {
  const pool = await getPool();
  await pool
    .request()
    .input('supplierId', sql.UniqueIdentifier, input.supplier_id)
    .input('action', sql.NVarChar(100), input.action)
    .input(
      'oldValue',
      sql.NVarChar(sql.MAX),
      input.old_value != null ? JSON.stringify(input.old_value) : null,
    )
    .input(
      'newValue',
      sql.NVarChar(sql.MAX),
      input.new_value != null ? JSON.stringify(input.new_value) : null,
    )
    .input('performedBy', sql.NVarChar(100), input.performed_by)
    .input('correlationId', sql.NVarChar(100), input.correlation_id ?? null)
    .query(`
      INSERT INTO supplier_audit_log
        (log_id, supplier_id, action, old_value, new_value,
         performed_by, performed_at, correlation_id)
      VALUES
        (NEWID(), @supplierId, @action, @oldValue, @newValue,
         @performedBy, GETUTCDATE(), @correlationId)
    `);
}

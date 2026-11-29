# Wave 53: audit_logs is append-only (DB MIGRATION, run deliberately)

Owner decision (auditor review, relayed 1:43 AM Nov 30): Postgres BEFORE UPDATE OR DELETE trigger on audit_logs; in the same additive migration remove the ON DELETE SET NULL cascade on audit_logs.organization_id and keep organization_id as an immutable UUID snapshot, not a mutating foreign key. Test that UPDATE and DELETE are rejected and org deletion neither breaks nor mutates the ledger. One alembic head.

Migration `alembic/versions/d2e3f4a5b6c7_audit_logs_append_only.py` (down_revision c1d2e3f4a5b6, the only head):
- drops the FK audit_logs.organization_id -> organizations (found by introspection); the column and its data stay
- function audit_logs_reject_mutation(), row trigger BEFORE UPDATE OR DELETE, statement trigger BEFORE TRUNCATE
- PostgreSQL only; SQLite is a no-op. Reversible (downgrade restores the SET NULL FK as NOT VALID).
Code: `AuditLog.organization_id` is a plain UUID column, and the two ORM relationships (AuditLog.organization, Organization.audit_logs) are removed, because an ORM org delete would otherwise try to UPDATE ledger rows to NULL.

Proof (real Postgres, throwaway database built by `alembic upgrade head`, `tests/test_wave53_audit_log_append_only.py`, 5 tests): single head d2e3f4a5b6c7; UPDATE (event and organization_id), DELETE and TRUNCATE all raise "append-only" and the row is unchanged; INSERT still works; deleting the organization succeeds and the ledger row is byte-identical afterwards; downgrade removes 2 triggers, upgrade restores them. Also green: audit tamper-evident, audit remediation, organization governance, SCIM, tenant isolation (44 tests, SQLite).

Caveats:
- Rows already NULLed by an earlier organization delete cannot be restored.
- A superuser or table owner can still `ALTER TABLE ... DISABLE TRIGGER`; this blocks the app and ordinary SQL, not a database owner. The hash chain remains the tamper-evidence for that case.
- Any retention purge of audit_logs would now fail by design. None exists in the code (searched); `audit_retention_days` is a stored setting only.
- Neon: the deploy workflow runs `alembic upgrade head` automatically after a push to master. Merge timing decides when this runs.

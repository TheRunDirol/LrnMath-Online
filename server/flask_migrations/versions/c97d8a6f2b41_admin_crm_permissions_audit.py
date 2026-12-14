"""Add server-enforced CRM roles and append-only audit details.

Revision ID: c97d8a6f2b41
Revises: 8b16e2a940fd
"""
from alembic import op
import sqlalchemy as sa

revision = "c97d8a6f2b41"
down_revision = "8b16e2a940fd"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("profiles", sa.Column("block_reason", sa.String(length=500), nullable=True))
    op.add_column("profiles", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("audit_logs", sa.Column("old_value", sa.JSON(), nullable=True))
    op.add_column("audit_logs", sa.Column("new_value", sa.JSON(), nullable=True))
    op.add_column("audit_logs", sa.Column("reason", sa.String(length=500), nullable=True))
    op.add_column("audit_logs", sa.Column("result", sa.String(length=24), server_default="success", nullable=False))
    op.add_column("audit_logs", sa.Column("request_key", sa.String(length=128), nullable=True))
    op.create_index("uq_audit_logs_request_key", "audit_logs", ["request_key"], unique=True)

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE profiles DROP CONSTRAINT IF EXISTS profiles_role_check")
        op.execute("ALTER TABLE profiles ADD CONSTRAINT profiles_role_check CHECK (role IN ('student','teacher','user','admin','super_admin','moderator','analyst'))")
        op.execute("""
            CREATE OR REPLACE FUNCTION lrnmath_deny_audit_log_mutation() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
              RAISE EXCEPTION 'audit log records are append only' USING ERRCODE = '42501';
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER audit_logs_append_only
            BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW EXECUTE FUNCTION lrnmath_deny_audit_log_mutation()
        """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs")
        op.execute("DROP FUNCTION IF EXISTS lrnmath_deny_audit_log_mutation()")
        op.execute("ALTER TABLE profiles DROP CONSTRAINT IF EXISTS profiles_role_check")
        op.execute("ALTER TABLE profiles ADD CONSTRAINT profiles_role_check CHECK (role IN ('student','teacher','admin'))")
    op.drop_index("uq_audit_logs_request_key", table_name="audit_logs")
    op.drop_column("audit_logs", "request_key")
    op.drop_column("audit_logs", "result")
    op.drop_column("audit_logs", "reason")
    op.drop_column("audit_logs", "new_value")
    op.drop_column("audit_logs", "old_value")
    op.drop_column("profiles", "deleted_at")
    op.drop_column("profiles", "block_reason")

"""Add server-persisted administrator notifications."""
from alembic import op
import sqlalchemy as sa


revision = "7ce20fe334da"
down_revision = "c97d8a6f2b41"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("campaign_id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["profiles.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["profiles.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_admin_notifications_campaign_id", "admin_notifications", ["campaign_id"])
    op.create_index("ix_admin_notifications_actor_id", "admin_notifications", ["actor_id"])
    op.create_index("ix_admin_notifications_user_id", "admin_notifications", ["user_id"])
    op.create_index("ix_admin_notifications_user_created", "admin_notifications", ["user_id", "created_at"])
    if op.get_bind().dialect.name == "postgresql":
        # Supabase grants new public tables and sequences to API roles by default.
        # Notifications are served only by the authenticated Flask API, whose
        # database role has BYPASSRLS; deny direct anon/authenticated access.
        op.execute("ALTER TABLE public.admin_notifications ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON TABLE public.admin_notifications FROM PUBLIC, anon, authenticated")
        op.execute("""
            DO $$
            DECLARE sequence_name text;
            BEGIN
              sequence_name := pg_get_serial_sequence('public.admin_notifications', 'id');
              IF sequence_name IS NOT NULL THEN
                EXECUTE format(
                  'REVOKE ALL ON SEQUENCE %s FROM PUBLIC, anon, authenticated',
                  sequence_name::regclass
                );
              END IF;
            END
            $$
        """)


def downgrade():
    op.drop_index("ix_admin_notifications_user_created", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_user_id", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_actor_id", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_campaign_id", table_name="admin_notifications")
    op.drop_table("admin_notifications")

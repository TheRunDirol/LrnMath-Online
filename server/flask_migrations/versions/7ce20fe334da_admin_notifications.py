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


def downgrade():
    op.drop_index("ix_admin_notifications_user_created", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_user_id", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_actor_id", table_name="admin_notifications")
    op.drop_index("ix_admin_notifications_campaign_id", table_name="admin_notifications")
    op.drop_table("admin_notifications")

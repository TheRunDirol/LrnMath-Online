"""Keep administrative campaign history when a recipient deletes an account.

Revision ID: a91f4c2d8e70
Revises: 7ce20fe334da
"""
from alembic import op
import sqlalchemy as sa

revision = "a91f4c2d8e70"
down_revision = "7ce20fe334da"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("profiles", sa.Column("deletion_started_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("admin_notifications_user_id_fkey", "admin_notifications", type_="foreignkey")
    op.alter_column("admin_notifications", "user_id", existing_type=sa.String(36), nullable=True)
    op.create_foreign_key("admin_notifications_user_id_fkey", "admin_notifications", "profiles",
                          ["user_id"], ["id"], ondelete="SET NULL")


def downgrade():
    connection=op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM profiles WHERE deletion_started_at IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Cannot downgrade while account deletions are pending or completed")
    if connection.execute(sa.text("SELECT 1 FROM admin_notifications WHERE user_id IS NULL LIMIT 1")).first():
        raise RuntimeError("Cannot downgrade while deleted-recipient campaign history exists")
    op.drop_constraint("admin_notifications_user_id_fkey", "admin_notifications", type_="foreignkey")
    op.alter_column("admin_notifications", "user_id", existing_type=sa.String(36), nullable=False)
    op.create_foreign_key("admin_notifications_user_id_fkey", "admin_notifications", "profiles",
                          ["user_id"], ["id"], ondelete="CASCADE")
    op.drop_column("profiles", "deletion_started_at")

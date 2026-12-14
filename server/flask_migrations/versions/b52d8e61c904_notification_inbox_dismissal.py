"""Allow a recipient to clear their inbox without deleting campaign history.

Revision ID: b52d8e61c904
Revises: a91f4c2d8e70
"""
from alembic import op
import sqlalchemy as sa

revision="b52d8e61c904"
down_revision="a91f4c2d8e70"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("admin_notifications",sa.Column("dismissed_at",sa.DateTime(timezone=True),nullable=True))


def downgrade():
    # Inbox state alone can be dropped; campaign rows are never removed.
    op.drop_column("admin_notifications","dismissed_at")

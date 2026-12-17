"""Add private support tickets and attachments."""
from alembic import op
import sqlalchemy as sa

revision = "f3a18c42d901"
down_revision = "e1b7c9d4a620"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("support_tickets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reply", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("replied_at", sa.DateTime(timezone=True)))
    op.create_index("ix_support_tickets_created_at", "support_tickets", ["created_at"])
    op.create_table("support_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content_type", sa.String(30), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False))
    op.create_index("ix_support_attachments_ticket_id", "support_attachments", ["ticket_id"])
    if op.get_bind().dialect.name == "postgresql":
        for table in ("support_tickets", "support_attachments"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"REVOKE ALL ON {table} FROM anon, authenticated")


def downgrade():
    op.drop_table("support_attachments")
    op.drop_table("support_tickets")

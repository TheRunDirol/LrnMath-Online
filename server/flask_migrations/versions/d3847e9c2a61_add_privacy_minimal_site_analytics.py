"""Add first-party Website events without storing IP addresses."""
from alembic import op
import sqlalchemy as sa

revision = "d3847e9c2a61"
down_revision = "da97f6384b21"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "site_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(length=64), nullable=False, unique=True),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("visitor_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("path", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint(
            "event_type IN ('page_view','registration','download','login')",
            name="ck_site_events_type",
        ),
    )
    op.create_index("ix_site_events_visitor_id", "site_events", ["visitor_id"])
    op.create_index("ix_site_events_user_id", "site_events", ["user_id"])
    op.create_index("ix_site_events_created_at", "site_events", ["created_at"])
    op.create_index("ix_site_events_type_created", "site_events", ["event_type", "created_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE public.site_events ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON public.site_events FROM anon, authenticated")


def downgrade():
    op.drop_table("site_events")

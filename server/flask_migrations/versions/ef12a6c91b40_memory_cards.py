"""Add a separate published memory card catalogue and review history."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "ef12a6c91b40"
down_revision = "da97f6384b21"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "memory_cards",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column("topic_id", sa.String(160), sa.ForeignKey("topics.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_url", sa.Text()),
        sa.Column("formulas", sa.JSON().with_variant(JSONB(), "postgresql"),
                  nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_memory_cards_topic_id", "memory_cards", ["topic_id"])
    op.create_table(
        "user_memory_card_reviews",
        sa.Column("event_id", sa.String(160), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("card_id", sa.String(160), sa.ForeignKey("memory_cards.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("result", sa.String(12), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("result IN ('known','repeat')", name="ck_memory_card_review_result"),
    )
    op.create_index("ix_user_memory_card_reviews_user_id", "user_memory_card_reviews", ["user_id"])
    op.create_index("ix_user_memory_card_reviews_card_id", "user_memory_card_reviews", ["card_id"])
    if op.get_bind().dialect.name == "postgresql":
        for table in ("memory_cards", "user_memory_card_reviews"):
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"REVOKE ALL ON public.{table} FROM anon, authenticated")


def downgrade():
    op.drop_table("user_memory_card_reviews")
    op.drop_table("memory_cards")

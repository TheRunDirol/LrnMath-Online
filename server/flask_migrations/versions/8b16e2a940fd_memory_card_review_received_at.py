"""Record server receipt time separately from the user's review time."""
from alembic import op
import sqlalchemy as sa


revision = "8b16e2a940fd"
down_revision = "mrg_d384_ef12"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user_memory_card_reviews",
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )


def downgrade():
    op.drop_column("user_memory_card_reviews", "received_at")

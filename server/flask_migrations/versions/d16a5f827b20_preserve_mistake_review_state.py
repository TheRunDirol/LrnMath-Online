"""Preserve review state and counters for mistake records.

Revision ID: d16a5f827b20
Revises: c4b9d271a8f3
"""
from alembic import op
import sqlalchemy as sa

revision = "d16a5f827b20"
down_revision = "c4b9d271a8f3"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mistake_records") as batch:
        batch.add_column(sa.Column("status",sa.String(16),nullable=False,server_default="open"))
        batch.add_column(sa.Column("times_missed",sa.Integer(),nullable=False,server_default="1"))
        batch.add_column(sa.Column("last_review_answer",sa.Text(),nullable=False,server_default=""))
    op.execute("UPDATE mistake_records SET status=CASE WHEN resolved THEN 'resolved' ELSE 'open' END")


def downgrade():
    with op.batch_alter_table("mistake_records") as batch:
        batch.drop_column("last_review_answer")
        batch.drop_column("times_missed")
        batch.drop_column("status")

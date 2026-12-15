"""Store optional manual translations beside stable content identifiers.

Revision ID: e1b7c9d4a620
Revises: d63a4e8b2190
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "e1b7c9d4a620"
down_revision = "d63a4e8b2190"
branch_labels = None
depends_on = None

TABLES = ("subjects", "topics", "lessons", "questions", "memory_cards", "exam_definitions")


def upgrade():
    for table in TABLES:
        op.add_column(table, sa.Column("translations", sa.JSON().with_variant(JSONB(), "postgresql"),
                                      nullable=False, server_default=sa.text("'{}'")))


def downgrade():
    connection = op.get_bind()
    for table in TABLES:
        # A downgrade must never silently discard manually entered translations.
        if connection.execute(sa.text(f"SELECT 1 FROM {table} WHERE translations <> '{{}}' LIMIT 1")).first():
            raise RuntimeError(f"Translations in {table} must be exported before downgrade")
    for table in reversed(TABLES):
        op.drop_column(table, "translations")

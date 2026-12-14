"""Add optional ISO 3166-1 alpha-2 country to profiles.

Revision ID: c41e7d093a62
Revises: b52d8e61c904
"""
from alembic import op
import sqlalchemy as sa

revision="c41e7d093a62"
down_revision="b52d8e61c904"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("profiles",sa.Column("country_code",sa.String(2),nullable=True))
    if op.get_bind().dialect.name=="postgresql":
        op.create_check_constraint("ck_profiles_country_code","profiles",
            "country_code IS NULL OR country_code ~ '^[A-Z]{2}$'")
    op.create_index("ix_profiles_country_code","profiles",["country_code"])


def downgrade():
    op.drop_index("ix_profiles_country_code",table_name="profiles")
    if op.get_bind().dialect.name=="postgresql":op.drop_constraint("ck_profiles_country_code","profiles",type_="check")
    op.drop_column("profiles","country_code")

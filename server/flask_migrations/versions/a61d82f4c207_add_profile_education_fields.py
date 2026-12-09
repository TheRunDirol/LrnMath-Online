"""Add optional personal profile fields."""
from alembic import op
import sqlalchemy as sa

revision = "a61d82f4c207"
down_revision = "f72bc84e1a09"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("profiles", sa.Column("birth_date", sa.Date(), nullable=True))
    op.add_column("profiles", sa.Column("education", sa.String(120), nullable=False, server_default=""))
    op.add_column("profiles", sa.Column("study_course", sa.String(80), nullable=False, server_default=""))

def downgrade():
    op.drop_column("profiles", "study_course")
    op.drop_column("profiles", "education")
    op.drop_column("profiles", "birth_date")

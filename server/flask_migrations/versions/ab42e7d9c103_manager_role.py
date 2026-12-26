"""Allow explicitly assigned educational managers."""
from alembic import op

revision = "ab42e7d9c103"
down_revision = "f3a18c42d901"
branch_labels = None
depends_on = None


def _roles(values):
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE profiles DROP CONSTRAINT IF EXISTS profiles_role_check")
        op.create_check_constraint("profiles_role_check", "profiles", f"role IN ({values})")


def upgrade():
    _roles("'student','teacher','user','admin','super_admin','moderator','analyst','manager'")


def downgrade():
    # An existing manager must be reassigned explicitly before rollback.
    _roles("'student','teacher','user','admin','super_admin','moderator','analyst'")

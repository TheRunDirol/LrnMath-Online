"""Track completion of required account onboarding."""
from alembic import op
import sqlalchemy as sa
revision="b43a8f23d119"
down_revision="a61d82f4c207"
branch_labels=None
depends_on=None
def upgrade():
    op.add_column("profiles",sa.Column("onboarding_completed",sa.Boolean(),nullable=False,server_default=sa.false()))
def downgrade():
    op.drop_column("profiles","onboarding_completed")

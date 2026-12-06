"""Store completed lessons separately from topic progress.

Revision ID: e893a2c7510c
Revises: d16a5f827b20
"""
from alembic import op
import sqlalchemy as sa

revision = "e893a2c7510c"
down_revision = "d16a5f827b20"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("user_lesson_progress",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("user_id",sa.String(36),sa.ForeignKey("profiles.id",ondelete="CASCADE"),nullable=False),
        sa.Column("lesson_id",sa.String(160),sa.ForeignKey("lessons.id",ondelete="CASCADE"),nullable=False),
        sa.Column("completed_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column("is_historical",sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.UniqueConstraint("user_id","lesson_id",name="uq_user_lesson_progress_user_lesson"))
    op.create_index("ix_user_lesson_progress_user_id","user_lesson_progress",["user_id"])
    op.create_index("ix_user_lesson_progress_lesson_id","user_lesson_progress",["lesson_id"])
    if op.get_bind().dialect.name=="postgresql":
        op.execute("ALTER TABLE user_lesson_progress ENABLE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY \"lesson progress self read\" ON user_lesson_progress FOR SELECT TO authenticated USING(user_id=auth.uid()::text)")


def downgrade():
    if op.get_bind().dialect.name=="postgresql":
        op.execute('DROP POLICY IF EXISTS "lesson progress self read" ON user_lesson_progress')
    op.drop_index("ix_user_lesson_progress_lesson_id",table_name="user_lesson_progress")
    op.drop_index("ix_user_lesson_progress_user_id",table_name="user_lesson_progress")
    op.drop_table("user_lesson_progress")

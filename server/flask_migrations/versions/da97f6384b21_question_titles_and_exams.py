"""Add question titles and configurable exams without rewriting exam history."""
from alembic import op
import sqlalchemy as sa

revision = "da97f6384b21"
down_revision = "b7e54e648f09"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("questions", sa.Column("title", sa.String(240), nullable=False, server_default=""))
    op.create_table(
        "exam_definitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.String(160), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("topic_ids", sa.JSON(), nullable=False),
        sa.Column("question_count", sa.Integer(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("pass_points", sa.Integer(), nullable=False),
        sa.Column("max_points", sa.Integer(), nullable=False),
        sa.Column("shuffle", sa.Boolean(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "exam_questions",
        sa.Column("exam_id", sa.String(36), sa.ForeignKey("exam_definitions.id"), primary_key=True),
        sa.Column("question_id", sa.String(160), sa.ForeignKey("questions.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        for table in ("exam_definitions", "exam_questions"):
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"REVOKE ALL ON public.{table} FROM anon, authenticated")
        op.execute("REVOKE ALL ON public.sync_events FROM anon, authenticated")
        op.execute("REVOKE ALL PRIVILEGES ON public.questions FROM anon, authenticated")
        op.execute(
            "REVOKE ALL PRIVILEGES (id, topic_id, title, question_text, question_type, difficulty, "
            "explanation, points, is_active, hint, image_url, formulas, created_by, created_at, updated_at) "
            "ON TABLE public.questions FROM anon, authenticated"
        )
        op.execute(
            "GRANT SELECT (id, topic_id, title, question_text, question_type, difficulty, points, "
            "is_active, hint, image_url, formulas, created_by, created_at, updated_at) "
            "ON public.questions TO authenticated"
        )


def downgrade():
    raise RuntimeError("Export exam definitions and question titles before removing them.")

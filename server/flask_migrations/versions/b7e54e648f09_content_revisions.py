"""Store immutable CMS drafts, publications and rollback history."""
from alembic import op
import sqlalchemy as sa

revision = "b7e54e648f09"
down_revision = "e9457fa2b410"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "content_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("material_id", sa.String(160), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_content_revisions_material", "content_revisions", ["kind", "material_id", "id"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE public.audit_logs ADD COLUMN IF NOT EXISTS target_id varchar(160)")
        op.execute("ALTER TABLE public.content_revisions ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON public.content_revisions FROM anon, authenticated")
    else:
        op.add_column("audit_logs", sa.Column("target_id", sa.String(160)))


def downgrade():
    raise RuntimeError("Export the editorial history before removing its table.")

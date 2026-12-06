"""Normalize imported learning history and pet state.

Revision ID: b760c9a821d4
Revises: 152146dfe3e5
"""
from alembic import op
import sqlalchemy as sa

revision = "b760c9a821d4"
down_revision = "152146dfe3e5"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("topics") as batch:
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("content_status", sa.String(length=16), nullable=False, server_default="missing"))
    with op.batch_alter_table("xp_events") as batch:
        batch.add_column(sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("user_notes") as batch:
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.add_column(sa.Column("client_id", sa.String(length=160), nullable=True))
        batch.create_unique_constraint("uq_user_notes_user_client", ["user_id", "client_id"])
    with op.batch_alter_table("exam_results") as batch:
        batch.add_column(sa.Column("external_id", sa.String(length=160), nullable=True))
        batch.add_column(sa.Column("details", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
        batch.add_column(sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_unique_constraint("uq_exam_results_user_external", ["user_id", "external_id"])
    with op.batch_alter_table("questions") as batch:
        batch.add_column(sa.Column("created_by", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
        batch.create_foreign_key("fk_questions_created_by_profiles", "profiles", ["created_by"], ["id"])
    op.create_table("historical_attempts",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("user_id", sa.String(36), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("source_id", sa.String(160), nullable=False), sa.Column("question_id", sa.String(160), sa.ForeignKey("questions.id"), nullable=True),
        sa.Column("subject", sa.String(200), nullable=False, server_default=""), sa.Column("topic", sa.String(200), nullable=False, server_default=""),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""), sa.Column("answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("expected", sa.Text(), nullable=False, server_default=""), sa.Column("locally_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "source_id", name="uq_historical_attempt_user_source"))
    op.create_index("ix_historical_attempts_user_id", "historical_attempts", ["user_id"])
    op.create_table("mistake_records",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("user_id", sa.String(36), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("source_id", sa.String(160), nullable=False), sa.Column("subject", sa.String(200), nullable=False, server_default=""),
        sa.Column("topic", sa.String(200), nullable=False, server_default=""), sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("answer", sa.Text(), nullable=False, server_default=""), sa.Column("resolved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "source_id", name="uq_mistake_records_user_source"))
    op.create_index("ix_mistake_records_user_id", "mistake_records", ["user_id"])
    op.create_table("historical_imports",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("user_id", sa.String(36), sa.ForeignKey("profiles.id"), nullable=False),
        sa.Column("source_hash", sa.String(64), nullable=False), sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False, server_default="0"), sa.UniqueConstraint("user_id", "source_hash", name="uq_historical_import_user_hash"))
    op.create_table("user_pets",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("profiles.id"), primary_key=True), sa.Column("pet_type", sa.String(80), nullable=False, server_default="Луми"),
        sa.Column("display_name", sa.String(80), nullable=False, server_default="Луми"), sa.Column("state", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    if op.get_bind().dialect.name == "postgresql":
        statements = [
            "alter table public.profiles enable row level security",
            "alter table public.user_progress enable row level security",
            "alter table public.xp_events enable row level security",
            "alter table public.user_achievements enable row level security",
            "alter table public.user_answers enable row level security",
            "alter table public.exam_results enable row level security",
            "alter table public.user_notes enable row level security",
            "alter table public.user_settings enable row level security",
            "alter table public.user_activity enable row level security",
            "alter table public.historical_attempts enable row level security",
            "alter table public.mistake_records enable row level security",
            "alter table public.historical_imports enable row level security",
            "alter table public.user_pets enable row level security",
            "alter table public.subjects enable row level security",
            "alter table public.topics enable row level security",
            "alter table public.lessons enable row level security",
            "alter table public.questions enable row level security",
            "alter table public.question_options enable row level security",
            "alter table public.question_answer_keys enable row level security",
            "alter table public.achievements enable row level security",
            "alter table public.audit_logs enable row level security",
            "alter table public.sync_events enable row level security",
            "create policy \"profile self read\" on public.profiles for select to authenticated using(id=auth.uid()::text)",
            "create policy \"xp self read\" on public.xp_events for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"achievements self read\" on public.user_achievements for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"answers self read\" on public.user_answers for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"activity self read\" on public.user_activity for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"published questions readable\" on public.questions for select to authenticated using(is_active=true)",
            "create policy \"options of published questions readable\" on public.question_options for select to authenticated using(exists(select 1 from public.questions q where q.id=question_id and q.is_active=true))",
            "create policy \"progress self read\" on public.user_progress for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"exams self read\" on public.exam_results for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"notes self read\" on public.user_notes for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"settings self read\" on public.user_settings for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"historical attempts self read\" on public.historical_attempts for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"mistakes self read\" on public.mistake_records for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"pets self read\" on public.user_pets for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"imports self read\" on public.historical_imports for select to authenticated using(user_id=auth.uid()::text)",
            "create policy \"active subjects readable\" on public.subjects for select to authenticated using(is_active=true)",
            "create policy \"active topics readable\" on public.topics for select to authenticated using(is_active=true)",
            "create policy \"published lessons readable\" on public.lessons for select to authenticated using(is_published=true)",
            "create policy \"achievements readable\" on public.achievements for select to authenticated using(true)",
            "create or replace function public.prevent_self_role_change() returns trigger language plpgsql security definer set search_path=public as $$ begin if old.role is distinct from new.role and auth.uid() is not null then raise exception 'Profile role can only be changed by a trusted server operation'; end if; return new; end; $$",
            "create trigger profiles_prevent_self_role_change before update on public.profiles for each row execute function public.prevent_self_role_change()",
        ]
        for statement in statements:
            op.execute(statement)


def downgrade():
    op.drop_table("user_pets")
    op.drop_table("historical_imports")
    op.drop_index("ix_mistake_records_user_id", table_name="mistake_records")
    op.drop_table("mistake_records")
    op.drop_index("ix_historical_attempts_user_id", table_name="historical_attempts")
    op.drop_table("historical_attempts")
    with op.batch_alter_table("topics") as batch:
        batch.drop_column("content_status")
        batch.drop_column("is_active")
    with op.batch_alter_table("exam_results") as batch:
        batch.drop_constraint("uq_exam_results_user_external", type_="unique")
        batch.drop_column("is_historical")
        batch.drop_column("details")
        batch.drop_column("external_id")
    with op.batch_alter_table("questions") as batch:
        batch.drop_constraint("fk_questions_created_by_profiles", type_="foreignkey")
        batch.drop_column("updated_at")
        batch.drop_column("created_at")
        batch.drop_column("created_by")
    with op.batch_alter_table("user_notes") as batch:
        batch.drop_constraint("uq_user_notes_user_client", type_="unique")
        batch.drop_column("client_id")
        batch.drop_column("created_at")
    with op.batch_alter_table("xp_events") as batch:
        batch.drop_column("is_historical")

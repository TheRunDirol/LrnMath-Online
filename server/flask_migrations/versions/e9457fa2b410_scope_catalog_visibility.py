"""Apply the publication state of ancestor records to direct Supabase reads."""

from alembic import op

revision = "e9457fa2b410"
down_revision = "c81420a67f31"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        ALTER POLICY "active topics readable" ON public.topics
        USING (is_active AND EXISTS (
            SELECT 1 FROM public.subjects s WHERE s.id = topics.subject_id AND s.is_active
        ))
    """)
    op.execute("""
        ALTER POLICY "published lessons readable" ON public.lessons
        USING (is_published AND EXISTS (
            SELECT 1 FROM public.topics t WHERE t.id = lessons.topic_id AND t.is_active
        ))
    """)
    op.execute("""
        ALTER POLICY "published questions readable" ON public.questions
        USING (is_active AND EXISTS (
            SELECT 1 FROM public.topics t WHERE t.id = questions.topic_id AND t.is_active
        ))
    """)


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute('ALTER POLICY "published questions readable" ON public.questions USING (is_active)')
    op.execute('ALTER POLICY "published lessons readable" ON public.lessons USING (is_published)')
    op.execute('ALTER POLICY "active topics readable" ON public.topics USING (is_active)')

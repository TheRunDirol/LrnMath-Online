"""Link per-topic progress to the canonical learning catalog.

Revision ID: c4b9d271a8f3
Revises: b760c9a821d4
"""
from alembic import op

revision = "c4b9d271a8f3"
down_revision = "b760c9a821d4"
branch_labels = None
depends_on = None


def upgrade():
    bind=op.get_bind()
    if bind.dialect.name=="postgresql":
        # NOT VALID preserves any legacy unmatched row without deleting it, while
        # enforcing the relationship for all newly written or updated progress.
        op.execute("""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='fk_user_progress_subject_catalog') THEN
            ALTER TABLE user_progress ADD CONSTRAINT fk_user_progress_subject_catalog
              FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE RESTRICT NOT VALID;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='fk_user_progress_topic_catalog') THEN
            ALTER TABLE user_progress ADD CONSTRAINT fk_user_progress_topic_catalog
              FOREIGN KEY (topic_id) REFERENCES topics(id) ON DELETE RESTRICT NOT VALID;
          END IF;
        END $$;
        """)
    else:
        with op.batch_alter_table("user_progress") as batch:
            batch.create_foreign_key("fk_user_progress_subject_catalog","subjects",["subject_id"],["id"],ondelete="RESTRICT")
            batch.create_foreign_key("fk_user_progress_topic_catalog","topics",["topic_id"],["id"],ondelete="RESTRICT")


def downgrade():
    with op.batch_alter_table("user_progress") as batch:
        batch.drop_constraint("fk_user_progress_topic_catalog",type_="foreignkey")
        batch.drop_constraint("fk_user_progress_subject_catalog",type_="foreignkey")

"""Persist achievement rules and support idempotent automatic inbox messages.

Revision ID: d63a4e8b2190
Revises: c41e7d093a62
"""
from alembic import op
import sqlalchemy as sa

revision="d63a4e8b2190"
down_revision="c41e7d093a62"
branch_labels=None
depends_on=None

LEGACY=(
    ("first-correct","Первое решение","Верно решить проверенное задание","✓",10,"correct_answers",1),
    ("first-topic","Первые шаги","Завершить первую тему","▤",20,"completed_topics",1),
    ("ten-answers","Начинающий математик","Решить 10 проверенных заданий","✎",20,"solved_questions",10),
    ("fifty-answers","Практик","Решить 50 проверенных заданий","⚡",50,"solved_questions",50),
    ("excellent-topic","Отличник","Набрать не менее 90% в теме после 5 проверенных ответов","★",40,"legacy_topic_accuracy",90),
    ("perfect-ten","Без ошибок","Правильно ответить на 10 последних заданий подряд","✓",50,"legacy_perfect_ten",10),
    ("five-topics","Исследователь","Завершить 5 тем","⌕",40,"completed_topics",5),
    ("three-day-streak","Марафонец","Заниматься 3 дня подряд","♨",30,"learning_streak",3),
    ("exam-pass","Экзаменатор","Сдать экзамен с результатом не ниже 60%","⚑",40,"passed_exams",1),
    ("discipline-master","Мастер дисциплины","Завершить все темы одной дисциплины","♜",100,"completed_disciplines",1),
    ("veteran","Ветеран","Накопить 500 XP","✦",75,"total_xp",500),
)


def upgrade():
    op.add_column("achievements",sa.Column("condition_type",sa.String(40),nullable=False,server_default="solved_questions"))
    op.add_column("achievements",sa.Column("condition_target",sa.Integer(),nullable=False,server_default="1"))
    op.add_column("achievements",sa.Column("is_active",sa.Boolean(),nullable=False,server_default=sa.true()))
    connection=op.get_bind()
    for key,name,description,icon,reward,condition,target in LEGACY:
        values=dict(key=key,name=name,description=description,icon=icon,reward=reward,condition=condition,target=target)
        connection.execute(sa.text("""INSERT INTO achievements
            (id,name,description,icon,xp_reward,condition_type,condition_target,is_active)
            VALUES (:key,:name,:description,:icon,:reward,:condition,:target,true)
            ON CONFLICT (id) DO NOTHING"""),values)
        connection.execute(sa.text("""UPDATE achievements SET condition_type=:condition,
            condition_target=:target WHERE id=:key"""),values)
    if connection.dialect.name=="postgresql":
        op.create_check_constraint("ck_achievements_condition_type","achievements",
            "condition_type IN ('correct_answers','solved_questions','completed_topics','completed_disciplines',"
            "'passed_exams','accuracy','learning_streak','total_xp','account_level',"
            "'legacy_topic_accuracy','legacy_perfect_ten')")
        op.create_check_constraint("ck_achievements_condition_target","achievements","condition_target >= 1")
    with op.batch_alter_table("admin_notifications") as batch:
        batch.alter_column("actor_id",existing_type=sa.String(36),nullable=True)
    op.add_column("admin_notifications",sa.Column("event_key",sa.String(128),nullable=True))
    op.create_index("uq_admin_notifications_event_key","admin_notifications",["event_key"],unique=True)


def downgrade():
    connection=op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM admin_notifications WHERE actor_id IS NULL LIMIT 1")).first():
        raise RuntimeError("Automatic notification history must be retained")
    if connection.execute(sa.text("SELECT 1 FROM achievements WHERE id NOT IN ("+
        ",".join("'"+row[0]+"'" for row in LEGACY)+") LIMIT 1")).first():
        raise RuntimeError("Custom achievement rules must be retained")
    op.drop_index("uq_admin_notifications_event_key",table_name="admin_notifications")
    op.drop_column("admin_notifications","event_key")
    with op.batch_alter_table("admin_notifications") as batch:
        batch.alter_column("actor_id",existing_type=sa.String(36),nullable=False)
    if connection.dialect.name=="postgresql":
        op.drop_constraint("ck_achievements_condition_target","achievements",type_="check")
        op.drop_constraint("ck_achievements_condition_type","achievements",type_="check")
    op.drop_column("achievements","is_active")
    op.drop_column("achievements","condition_target")
    op.drop_column("achievements","condition_type")

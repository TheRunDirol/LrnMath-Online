from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from .extensions import db


class SupportTicket(db.Model):
    __tablename__ = "support_tickets"
    id = db.Column(db.String(36), primary_key=True)
    email = db.Column(db.String(320), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="open")
    reply = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    replied_at = db.Column(db.DateTime(timezone=True))


class SupportAttachment(db.Model):
    __tablename__ = "support_attachments"
    id = db.Column(db.String(36), primary_key=True)
    ticket_id = db.Column(db.String(36), db.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    content_type = db.Column(db.String(30), nullable=False)
    content = db.Column(db.LargeBinary, nullable=False)

class Profile(db.Model):
    __tablename__ = "profiles"
    id = db.Column(db.String(36), primary_key=True)
    email = db.Column(db.String(320))
    username = db.Column(db.String(80))
    avatar_url = db.Column(db.Text)
    birth_date = db.Column(db.Date, nullable=True)
    country_code = db.Column(db.String(2), nullable=True, index=True)
    education = db.Column(db.String(120), nullable=False, default="", server_default="")
    study_course = db.Column(db.String(80), nullable=False, default="", server_default="")
    onboarding_completed = db.Column(db.Boolean, nullable=False, default=False, server_default=sa.false())
    # Preserve the existing PostgreSQL CHECK constraint and legacy role values;
    # the public/admin API exposes non-admin accounts uniformly as `user`.
    role = db.Column(db.String(16), nullable=False, default="student")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    deletion_started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.Index("uq_profiles_username_lower", db.func.lower(username), unique=True),)

class XpEvent(db.Model):
    __tablename__ = "xp_events"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    amount = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(160), nullable=False)
    idempotency_key = db.Column(db.String(128), nullable=False)
    is_historical = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "idempotency_key"),)

class UserProgress(db.Model):
    __tablename__ = "user_progress"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    subject_id = db.Column(db.String(160), db.ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False)
    topic_id = db.Column(db.String(160), db.ForeignKey("topics.id", ondelete="RESTRICT"), nullable=False)
    progress = db.Column(db.Float, nullable=False, default=0)
    completed = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "subject_id", "topic_id"),)

class UserLessonProgress(db.Model):
    __tablename__ = "user_lesson_progress"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = db.Column(db.String(160), db.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    is_historical = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (db.UniqueConstraint("user_id", "lesson_id"),)

class Note(db.Model):
    __tablename__ = "user_notes"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False, default="")
    client_id = db.Column(db.String(160), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "client_id"),)

class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False)
    action = db.Column(db.String(120), nullable=False)
    target_type = db.Column(db.String(80))
    target_id = db.Column(db.String(160))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class AdminNotification(db.Model):
    __tablename__ = "admin_notifications"
    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.String(36), nullable=False, index=True)
    actor_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=True, index=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    title = db.Column(db.String(140), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), server_default=sa.text("CURRENT_TIMESTAMP"))
    read_at = db.Column(db.DateTime(timezone=True), nullable=True)
    dismissed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    event_key = db.Column(db.String(128), nullable=True)
    __table_args__ = (db.Index("ix_admin_notifications_user_created", "user_id", "created_at"),
                      db.Index("uq_admin_notifications_event_key", "event_key", unique=True))

class Subject(db.Model):
    __tablename__ = "subjects"
    id = db.Column(db.String(160), primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    description = db.Column(db.Text, nullable=False, default="")
    position = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

class Topic(db.Model):
    __tablename__ = "topics"
    id = db.Column(db.String(160), primary_key=True)
    subject_id = db.Column(db.String(160), db.ForeignKey("subjects.id"), nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    description = db.Column(db.Text, nullable=False, default="")
    position = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    content_status = db.Column(db.String(16), nullable=False, default="missing")

class Lesson(db.Model):
    __tablename__ = "lessons"
    id = db.Column(db.String(160), primary_key=True)
    topic_id = db.Column(db.String(160), db.ForeignKey("topics.id"), nullable=False, index=True)
    title = db.Column(db.String(240), nullable=False)
    content = db.Column(db.JSON, nullable=False, default=dict)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    position = db.Column(db.Integer, nullable=False, default=0)
    is_published = db.Column(db.Boolean, nullable=False, default=False)
    content_status = db.Column(db.String(16), nullable=False, default="partial")

class ContentRevision(db.Model):
    __tablename__ = "content_revisions"
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(12), nullable=False)
    material_id = db.Column(db.String(160), nullable=False)
    action = db.Column(db.String(20), nullable=False)
    snapshot = db.Column(db.JSON, nullable=False)
    actor_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.Index("ix_content_revisions_material", "kind", "material_id", "id"),)

class Question(db.Model):
    __tablename__ = "questions"
    id = db.Column(db.String(160), primary_key=True)
    topic_id = db.Column(db.String(160), db.ForeignKey("topics.id"), nullable=False, index=True)
    title = db.Column(db.String(240), nullable=False, default="", server_default="")
    question_text = db.Column(db.Text, nullable=False)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    question_type = db.Column(db.String(32), nullable=False, default="choice")
    difficulty = db.Column(db.String(24), nullable=False, default="medium")
    explanation = db.Column(db.Text, nullable=False, default="")
    points = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=False)
    hint = db.Column(db.Text, nullable=False, default="")
    image_url = db.Column(db.Text)
    formulas = db.Column(db.JSON, nullable=False, default=list)
    created_by = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class QuestionAnswerKey(db.Model):
    __tablename__ = "question_answer_keys"
    question_id = db.Column(db.String(160), db.ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    answer = db.Column(db.JSON, nullable=False)
    validator = db.Column(db.String(32), nullable=False, default="builtin")

class QuestionOption(db.Model):
    __tablename__ = "question_options"
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.String(160), db.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_text = db.Column(db.Text, nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)

class MemoryCard(db.Model):
    __tablename__ = "memory_cards"
    id = db.Column(db.String(160), primary_key=True)
    topic_id = db.Column(db.String(160), db.ForeignKey("topics.id", ondelete="RESTRICT"), nullable=False, index=True)
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    description = db.Column(db.Text, nullable=False, default="", server_default="")
    image_url = db.Column(db.Text)
    formulas = db.Column(db.JSON().with_variant(JSONB(), "postgresql"),
                         nullable=False, default=list, server_default=sa.text("'[]'"))
    is_published = db.Column(db.Boolean, nullable=False, default=False, server_default=sa.false())
    is_archived = db.Column(db.Boolean, nullable=False, default=False, server_default=sa.false())
    version = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    created_by = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc), server_default=sa.text("CURRENT_TIMESTAMP"))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc),
                           server_default=sa.text("CURRENT_TIMESTAMP"))

class UserMemoryCardReview(db.Model):
    __tablename__ = "user_memory_card_reviews"
    event_id = db.Column(db.String(160), primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    card_id = db.Column(db.String(160), db.ForeignKey("memory_cards.id", ondelete="RESTRICT"), nullable=False, index=True)
    result = db.Column(db.String(12), nullable=False)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc), server_default=sa.text("CURRENT_TIMESTAMP"))
    received_at = db.Column(db.DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc), server_default=sa.text("CURRENT_TIMESTAMP"))
    __table_args__ = (db.CheckConstraint("result IN ('known','repeat')", name="ck_memory_card_review_result"),)

class UserAnswer(db.Model):
    __tablename__ = "user_answers"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    question_id = db.Column(db.String(160), db.ForeignKey("questions.id"), nullable=False)
    selected_answer = db.Column(db.JSON, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class Achievement(db.Model):
    __tablename__ = "achievements"
    id = db.Column(db.String(120), primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    icon = db.Column(db.String(120), nullable=False, default="")
    xp_reward = db.Column(db.Integer, nullable=False, default=0)
    condition_type = db.Column(db.String(40), nullable=False, default="solved_questions", server_default="solved_questions")
    condition_target = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=sa.true())

class UserAchievement(db.Model):
    __tablename__ = "user_achievements"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    achievement_id = db.Column(db.String(120), db.ForeignKey("achievements.id"), nullable=False)
    earned_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "achievement_id"),)

class ExamResult(db.Model):
    __tablename__ = "exam_results"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    score = db.Column(db.Float, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    correct_answers = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    external_id = db.Column(db.String(160), nullable=True)
    details = db.Column(db.JSON, nullable=False, default=list)
    is_historical = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (db.UniqueConstraint("user_id", "external_id"),)

class UserSetting(db.Model):
    __tablename__ = "user_settings"
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), primary_key=True)
    pet = db.Column(db.String(80), nullable=False, default="Луми")
    preferences = db.Column(db.JSON, nullable=False, default=dict)

class SyncEvent(db.Model):
    __tablename__ = "sync_events"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    event_key = db.Column(db.String(128), nullable=False)
    event_type = db.Column(db.String(80), nullable=False)
    payload = db.Column(db.JSON, nullable=False)
    applied_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "event_key"),)

class UserActivity(db.Model):
    __tablename__ = "user_activity"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    event_key = db.Column(db.String(128), nullable=False)
    event_type = db.Column(db.String(80), nullable=False)
    payload = db.Column(db.JSON, nullable=False)
    occurred_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "event_key"),)

class SiteEvent(db.Model):
    """Privacy-minimal first-party Website analytics (no IP or query-string data)."""
    __tablename__ = "site_events"
    id = db.Column(db.Integer, primary_key=True)
    event_key = db.Column(db.String(64), nullable=False, unique=True)
    event_type = db.Column(db.String(24), nullable=False)
    visitor_id = db.Column(db.String(36), nullable=False, index=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    path = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    __table_args__ = (
        db.CheckConstraint("event_type IN ('page_view','registration','download','login')", name="ck_site_events_type"),
        db.Index("ix_site_events_type_created", "event_type", "created_at"),
    )

class HistoricalAttempt(db.Model):
    __tablename__ = "historical_attempts"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    source_id = db.Column(db.String(160), nullable=False)
    question_id = db.Column(db.String(160), db.ForeignKey("questions.id"), nullable=True)
    subject = db.Column(db.String(200), nullable=False, default="")
    topic = db.Column(db.String(200), nullable=False, default="")
    prompt = db.Column(db.Text, nullable=False, default="")
    answer = db.Column(db.Text, nullable=False, default="")
    expected = db.Column(db.Text, nullable=False, default="")
    locally_correct = db.Column(db.Boolean, nullable=False, default=False)
    is_historical = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "source_id"),)

class MistakeRecord(db.Model):
    __tablename__ = "mistake_records"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False, index=True)
    source_id = db.Column(db.String(160), nullable=False)
    subject = db.Column(db.String(200), nullable=False, default="")
    topic = db.Column(db.String(200), nullable=False, default="")
    prompt = db.Column(db.Text, nullable=False, default="")
    answer = db.Column(db.Text, nullable=False, default="")
    resolved = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(16), nullable=False, default="open")
    times_missed = db.Column(db.Integer, nullable=False, default=1)
    last_review_answer = db.Column(db.Text, nullable=False, default="")
    is_historical = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "source_id"),)

class HistoricalImport(db.Model):
    __tablename__ = "historical_imports"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), nullable=False)
    source_hash = db.Column(db.String(64), nullable=False)
    imported_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    record_count = db.Column(db.Integer, nullable=False, default=0)
    __table_args__ = (db.UniqueConstraint("user_id", "source_hash"),)

class UserPet(db.Model):
    __tablename__ = "user_pets"
    user_id = db.Column(db.String(36), db.ForeignKey("profiles.id"), primary_key=True)
    pet_type = db.Column(db.String(80), nullable=False, default="Луми")
    display_name = db.Column(db.String(80), nullable=False, default="Луми")
    state = db.Column(db.JSON, nullable=False, default=dict)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class ExamDefinition(db.Model):
    __tablename__ = "exam_definitions"
    id = db.Column(db.String(36), primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    description = db.Column(db.Text, nullable=False)
    translations = db.Column(db.JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=dict, server_default=sa.text("'{}'"))
    subject_id = db.Column(db.String(160), db.ForeignKey("subjects.id"), nullable=False)
    topic_ids = db.Column(db.JSON, nullable=False)
    question_count = db.Column(db.Integer, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    pass_points = db.Column(db.Integer, nullable=False)
    max_points = db.Column(db.Integer, nullable=False)
    shuffle = db.Column(db.Boolean, nullable=False)
    archived = db.Column(db.Boolean, nullable=False, default=False)


class ExamQuestion(db.Model):
    __tablename__ = "exam_questions"
    exam_id = db.Column(db.String(36), db.ForeignKey("exam_definitions.id"), primary_key=True)
    question_id = db.Column(db.String(160), db.ForeignKey("questions.id"), primary_key=True)
    position = db.Column(db.Integer, nullable=False)

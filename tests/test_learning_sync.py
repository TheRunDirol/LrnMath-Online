"""Current question state and achievement reconciliation across clients."""
from flask import g
from inspect import unwrap

from tests.test_online_api import app  # shared isolated SQLite fixture
from server.app.extensions import db
from server.app.models import Profile, Subject, Topic, Question, UserAnswer, UserAchievement, SyncEvent, UserActivity
from server.app import routes


def test_latest_answer_state_drives_progress_and_awards(app):
    with app.app_context(), app.test_request_context():
        g.user_id = "student"
        db.session.add_all([
            Profile(id="student", email="student@example.test"),
            Subject(id="math", name="Математика"),
            Topic(id="fractions", subject_id="math", name="Дроби"),
            Question(id="q1", topic_id="fractions", question_text="1/2?", is_active=True),
            Question(id="q2", topic_id="fractions", question_text="1/3?", is_active=True),
            Question(id="archived", topic_id="fractions", question_text="Старый", is_active=False),
        ])
        db.session.commit()

        def answer(question_id, correct):
            db.session.add(UserAnswer(user_id="student", question_id=question_id,
                                      selected_answer="x", is_correct=correct))
            db.session.commit()
            return routes.progress.__wrapped__().json["items"][0]

        row = answer("q1", True)
        assert (row["answered"], row["correct"], row["progress"]) == (1, 1, 50)
        routes.learning_awards(); db.session.commit()
        assert UserAchievement.query.filter_by(user_id="student", achievement_id="first-correct").count() == 1

        row = answer("q1", False)
        assert (row["answered"], row["correct"], row["incorrect"], row["progress"]) == (1, 0, 1, 0)
        row = answer("q1", True)
        assert (row["answered"], row["correct"], row["progress"]) == (1, 1, 50)
        row = answer("archived", True)
        assert (row["answered"], row["correct"], row["total"]) == (1, 1, 2)
        row = answer("q2", False)
        assert (row["answered"], row["correct"], row["incorrect"], row["progress"]) == (2, 1, 1, 50)
        routes.learning_awards(); routes.learning_awards(); db.session.commit()
        assert UserAchievement.query.filter_by(user_id="student", achievement_id="first-correct").count() == 1
        assert UserAchievement.query.filter_by(user_id="student", achievement_id="ten-answers").count() == 0


def test_replayed_sync_event_is_idempotent_and_client_award_is_untrusted(app):
    with app.app_context():
        db.session.add(Profile(id="student",email="student@example.test"))
        db.session.commit()
        event={"id":"offline-retry-1","type":"achievement",
               "payload":{"achievement_id":"first-correct","earned_at":"2026-01-01T00:00:00Z"}}
        for _ in range(2):
            with app.test_request_context(json={"events":[event]}):
                g.user_id="student"
                response=unwrap(routes.sync_push)()
                assert response.json["applied"]==[event["id"]]
        assert SyncEvent.query.filter_by(user_id="student",event_key=event["id"]).count()==1
        assert UserActivity.query.filter_by(user_id="student",event_key=event["id"]).count()==1
        assert UserAchievement.query.filter_by(user_id="student").count()==0


def test_pull_reconciles_verified_award_after_relogin(app):
    with app.app_context():
        db.session.add_all([
            Profile(id="student",email="student@example.test"),
            Subject(id="math",name="Математика"),
            Topic(id="fractions",subject_id="math",name="Дроби"),
            Question(id="q1",topic_id="fractions",question_text="1/2?",is_active=True),
            UserAnswer(user_id="student",question_id="q1",selected_answer="yes",is_correct=True),
        ])
        db.session.commit()
        for _ in range(2):
            with app.test_request_context("/api/v1/sync/pull?after=0"):
                g.user_id="student"
                result=unwrap(routes.sync_pull)().json
                assert "first-correct" in {award["id"] for award in result["achievements"]}
        assert UserAchievement.query.filter_by(user_id="student",achievement_id="first-correct").count()==1

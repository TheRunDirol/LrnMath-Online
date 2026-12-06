from functools import wraps
from datetime import datetime, timezone
import json
import re
from uuid import uuid4
from core.exam_rules import grade_for
from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
import jwt
from jwt import PyJWKClient
from core.lesson_ids import stable_id
from .extensions import db, limiter
from .models import (Profile, Note, UserProgress, UserSetting, XpEvent,
                     Subject, Topic, Lesson, Question, QuestionOption,
                     UserAnswer, ExamResult, Achievement, UserAchievement,
                     AuditLog, SyncEvent, QuestionAnswerKey)
from .models import UserActivity, HistoricalAttempt, HistoricalImport, MistakeRecord, UserPet, UserLessonProgress

api = Blueprint("api_v1", __name__, url_prefix="/api/v1")
_USERNAME_RE=re.compile(r"^[A-Za-z0-9_.-]{3,32}$")

def _valid_username(value):
    return isinstance(value,str) and bool(_USERNAME_RE.fullmatch(value.strip()))

def _legacy_datetime(value):
    if not value:return None
    try:
        parsed=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError,ValueError):return None

def require_user(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        token = request.headers.get("Authorization", "")
        if not token.startswith("Bearer "):
            return jsonify(error="Требуется авторизация"), 401
        try:
            client = current_app.extensions.get("supabase_jwks")
            if client is None:
                url = current_app.config["SUPABASE_JWKS_URL"]
                if not url:
                    return jsonify(error="Авторизация пока не настроена"), 503
                client = PyJWKClient(url)
                current_app.extensions["supabase_jwks"] = client
            value = token[7:]
            key = client.get_signing_key_from_jwt(value).key
            claims = jwt.decode(value, key, algorithms=["ES256", "RS256"],
                issuer=current_app.config["SUPABASE_JWT_ISSUER"],
                audience="authenticated", options={"require": ["exp","sub","iss"]})
            g.user_id, g.user_email = claims["sub"], claims.get("email")
            account=Profile.query.get(g.user_id)
            if account is not None and not account.is_active:
                return jsonify(error="Аккаунт заблокирован"),403
            if account is None:
                metadata=claims.get("user_metadata") or {}
                candidate=metadata.get("username") if isinstance(metadata,dict) else None
                if not _valid_username(candidate):candidate=None
                db.session.add(Profile(id=g.user_id,email=g.user_email,username=candidate,role="student"))
                db.session.commit()
            elif g.user_email and account.email != g.user_email:
                account.email=g.user_email
                db.session.commit()
        except (jwt.PyJWTError, KeyError, ValueError):
            return jsonify(error="Недействительная или просроченная сессия"), 401
        return fn(*args, **kwargs)
    return wrapped

@api.get("/health")
def health():
    return jsonify(status="ok")

@api.get("/me")
@require_user
def profile():
    item = Profile.query.get(g.user_id)
    if item is None:
        item = Profile(id=g.user_id, email=g.user_email)
        db.session.add(item)
        db.session.commit()
    return jsonify(id=item.id,email=item.email,username=item.username,
                   avatar_url=item.avatar_url,role=item.role,is_active=item.is_active,
                   created_at=item.created_at.isoformat() if item.created_at else None)

@api.get("/auth/username-availability")
@limiter.limit("30 per minute")
def username_availability():
    username=request.args.get("username","").strip()
    if not _valid_username(username):
        return jsonify(error="Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -"),400
    if not current_app.config.get("ONLINE_AUTH_CONFIGURED"):
        return jsonify(error="Регистрация временно недоступна. Попробуйте позже."),503
    try:
        taken=Profile.query.filter(db.func.lower(Profile.username)==username.lower()).first() is not None
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Регистрация временно недоступна. Попробуйте позже."),503
    return jsonify(available=not taken)

@api.get("/me/progress")
@require_user
def progress():
    rows = UserProgress.query.filter_by(user_id=g.user_id).all()
    return jsonify(items=[{"subject_id":x.subject_id,"topic_id":x.topic_id,
        "progress":x.progress,"completed":x.completed} for x in rows])

@api.get("/me/lessons")
@require_user
def my_lessons():
    rows=(db.session.query(Lesson,UserLessonProgress,Topic,Subject)
        .join(Topic,Lesson.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
        .outerjoin(UserLessonProgress,(UserLessonProgress.lesson_id==Lesson.id)&(UserLessonProgress.user_id==g.user_id))
        .filter(Lesson.is_published.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True))
        .order_by(Subject.position,Topic.position,Lesson.position).all())
    return jsonify(items=[dict(id=lesson.id,title=lesson.title,content=lesson.content,topic_id=topic.id,topic=topic.name,
        subject_id=subject.id,subject=subject.name,completed=completion is not None,
        completed_at=completion.completed_at.isoformat() if completion else None,
        is_historical=completion.is_historical if completion else False)
        for lesson,completion,topic,subject in rows])

@api.post("/me/lessons/<lesson_id>/complete")
@require_user
@limiter.limit("60 per minute")
def complete_lesson(lesson_id):
    lesson=Lesson.query.filter_by(id=lesson_id,is_published=True).first()
    if lesson is None:return jsonify(error="Опубликованный урок не найден"),404
    row=UserLessonProgress.query.filter_by(user_id=g.user_id,lesson_id=lesson.id).first()
    created=row is None
    if created:
        row=UserLessonProgress(user_id=g.user_id,lesson_id=lesson.id,is_historical=False)
        db.session.add(row)
        db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="lesson_complete",
            payload={"lesson_id":lesson.id,"completed":True,"is_historical":False}))
    db.session.commit()
    return jsonify(lesson_id=lesson.id,completed=True,completed_at=row.completed_at.isoformat(),already_completed=not created)

@api.get("/me/notes")
@require_user
def notes():
    rows = Note.query.filter_by(user_id=g.user_id).order_by(Note.updated_at.desc()).all()
    return jsonify(items=[{"id":x.id,"title":x.title,"content":x.content,
        "created_at":x.created_at.isoformat(),"updated_at":x.updated_at.isoformat()} for x in rows])

@api.post("/me/notes")
@require_user
@limiter.limit("30 per minute")
def create_note():
    data = request.get_json(silent=True) or {}
    title, content = data.get("title"), data.get("content", "")
    if not isinstance(title,str) or not title.strip() or len(title)>200:
        return jsonify(error="Некорректный заголовок"),400
    if not isinstance(content,str) or len(content)>50000:
        return jsonify(error="Некорректное содержимое"),400
    item=Note(user_id=g.user_id,title=title.strip(),content=content)
    db.session.add(item)
    db.session.commit()
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":item.id,"title":item.title,"content":item.content,"deleted":False}))
    db.session.commit()
    return jsonify(id=item.id,title=item.title,content=item.content),201

@api.get("/me/history")
@require_user
def my_history():
    rows=UserActivity.query.filter_by(user_id=g.user_id).order_by(UserActivity.occurred_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in rows])

@api.get("/me/exams")
@require_user
def my_exams():
    rows=ExamResult.query.filter_by(user_id=g.user_id).order_by(ExamResult.completed_at.desc()).limit(200).all()
    return jsonify(items=[dict(id=x.id,score=x.score,total_questions=x.total_questions,correct_answers=x.correct_answers,completed_at=x.completed_at.isoformat(),details=x.details,is_historical=x.is_historical) for x in rows])

@api.get("/me/achievements")
@require_user
def my_achievements():
    rows=UserAchievement.query.filter_by(user_id=g.user_id).all()
    items=[]
    for earned in rows:
        item=Achievement.query.get(earned.achievement_id)
        if item:items.append(dict(id=item.id,name=item.name,description=item.description,icon=item.icon,earned_at=earned.earned_at.isoformat()))
    return jsonify(items=items)

@api.get("/me/attempts")
@require_user
def my_attempts():
    rows=UserAnswer.query.filter_by(user_id=g.user_id).order_by(UserAnswer.created_at.desc()).limit(500).all()
    items=[]
    for row in rows:
        question=Question.query.get(row.question_id)
        items.append(dict(id=row.id,question_id=row.question_id,prompt=question.question_text if question else "",
            answer=row.selected_answer,is_correct=row.is_correct,verified=True,is_historical=False,created_at=row.created_at.isoformat()))
    legacy=HistoricalAttempt.query.filter_by(user_id=g.user_id).order_by(HistoricalAttempt.created_at.desc()).limit(500).all()
    items.extend(dict(id=x.source_id,question_id=x.question_id,prompt=x.prompt,answer=x.answer,is_correct=x.locally_correct,
        verified=x.question_id is not None,is_historical=x.is_historical,created_at=x.created_at.isoformat()) for x in legacy)
    items.sort(key=lambda x:x["created_at"],reverse=True)
    return jsonify(items=items[:500])

@api.get("/me/mistakes")
@require_user
def my_mistakes():
    rows=MistakeRecord.query.filter_by(user_id=g.user_id).order_by(MistakeRecord.created_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.source_id,subject=x.subject,topic=x.topic,prompt=x.prompt,answer=x.answer,
        resolved=x.resolved,status=x.status,times_missed=x.times_missed,last_review_answer=x.last_review_answer,
        is_historical=x.is_historical,created_at=x.created_at.isoformat()) for x in rows])

@api.patch("/me/notes/<int:note_id>")
@require_user
def update_note(note_id):
    item=Note.query.filter_by(id=note_id,user_id=g.user_id).first_or_404()
    data=request.get_json(silent=True) or {}
    if "title" in data:
        if not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>200:return jsonify(error="Некорректный заголовок"),400
        item.title=data["title"].strip()
    if "content" in data:
        if not isinstance(data["content"],str) or len(data["content"])>50000:return jsonify(error="Некорректное содержимое"),400
        item.content=data["content"]
    db.session.commit()
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":item.id,"title":item.title,"content":item.content,"deleted":False}))
    db.session.commit(); return jsonify(id=item.id,title=item.title,content=item.content)

@api.delete("/me/notes/<int:note_id>")
@require_user
def delete_note(note_id):
    item=Note.query.filter_by(id=note_id,user_id=g.user_id).first_or_404()
    db.session.delete(item)
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="note",payload={"id":note_id,"deleted":True}))
    db.session.commit(); return "",204

def require_admin(fn):
    @wraps(fn)
    @require_user
    def wrapped(*args, **kwargs):
        user = Profile.query.get(g.user_id)
        if user is None or user.role != "admin" or not user.is_active:
            return jsonify(error="Недостаточно прав"), 403
        return fn(*args, **kwargs)
    return wrapped

@api.patch("/me")
@require_user
def update_profile():
    data = request.get_json(silent=True) or {}
    user = Profile.query.get(g.user_id)
    if user is None:
        user = Profile(id=g.user_id, email=g.user_email)
        db.session.add(user)
    if "username" in data:
        name = data["username"]
        if not _valid_username(name):
            return jsonify(error="Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -"), 400
        name=name.strip()
        existing=Profile.query.filter(db.func.lower(Profile.username)==name.lower(),Profile.id!=g.user_id).first()
        if existing:return jsonify(error="Этот никнейм уже занят"),409
        user.username = name
    if "avatar_url" in data:
        value = data["avatar_url"]
        if value is not None and (not isinstance(value, str) or len(value) > 2048 or not value.startswith(("https://","http://"))):
            return jsonify(error="Некорректная ссылка аватара"), 400
        user.avatar_url = value
    try:db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Этот никнейм уже занят"),409
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="profile",payload={"username":user.username,"avatar_url":user.avatar_url}))
    db.session.commit()
    return jsonify(id=user.id,email=user.email,username=user.username,avatar_url=user.avatar_url,
        role=user.role,is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None)

@api.get("/me/settings")
@require_user
def get_settings():
    item = UserSetting.query.get(g.user_id)
    pet=UserPet.query.get(g.user_id)
    return jsonify(pet=pet.pet_type if pet else (item.pet if item else "Луми"),pet_name=pet.display_name if pet else "Луми",pet_state=pet.state if pet else {},preferences=item.preferences if item else {})

@api.patch("/me/settings")
@require_user
def update_settings():
    data = request.get_json(silent=True) or {}
    item = UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
    if "pet" in data:
        if not isinstance(data["pet"], str) or len(data["pet"]) > 80:
            return jsonify(error="Некорректный питомец"), 400
        item.pet = data["pet"]
        pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
        pet.pet_type=data["pet"]
        if isinstance(data.get("pet_name"),str):pet.display_name=data["pet_name"][:80]
        if isinstance(data.get("pet_state"),dict):pet.state=data["pet_state"]
        db.session.add(pet)
    if "preferences" in data:
        if not isinstance(data["preferences"], dict):
            return jsonify(error="Настройки должны быть объектом"), 400
        item.preferences = data["preferences"]
    db.session.add(item)
    pet=UserPet.query.get(g.user_id)
    db.session.add(UserActivity(user_id=g.user_id,event_key=str(uuid4()),event_type="settings",payload={
        "pet":item.pet,"pet_name":pet.display_name if pet else "Луми","pet_state":pet.state if pet else {},"preferences":item.preferences}))
    db.session.commit()
    return jsonify(pet=item.pet, preferences=item.preferences)

@api.get("/me/stats")
@require_user
def stats():
    xp = db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount), 0)).filter_by(user_id=g.user_id).scalar()
    completed = UserProgress.query.filter_by(user_id=g.user_id, completed=True).count()
    completed_lessons=UserLessonProgress.query.filter_by(user_id=g.user_id).count()
    answers = UserAnswer.query.filter_by(user_id=g.user_id)
    total, correct = answers.count(), answers.filter_by(is_correct=True).count()
    return jsonify(xp=int(xp), level=int(xp)//100+1, completed_topics=completed,
                   answered=total, accuracy=round(correct*100/total, 1) if total else 0,
                   exams=ExamResult.query.filter_by(user_id=g.user_id).count(),completed_lessons=completed_lessons)

@api.get("/subjects")
def subjects():
    rows = Subject.query.filter_by(is_active=True).order_by(Subject.position).all()
    return jsonify(items=[dict(id=x.id,name=x.name,description=x.description) for x in rows])

@api.get("/subjects/<subject_id>/topics")
def subject_topics(subject_id):
    rows = Topic.query.filter_by(subject_id=subject_id,is_active=True).order_by(Topic.position).all()
    return jsonify(items=[dict(id=x.id,name=x.name,description=x.description,content_status=x.content_status) for x in rows])

@api.get("/topics/<topic_id>")
def topic_detail(topic_id):
    topic = Topic.query.get_or_404(topic_id)
    if not topic.is_active:return jsonify(error="Тема недоступна"),404
    lessons = Lesson.query.filter_by(topic_id=topic_id,is_published=True).order_by(Lesson.position).all()
    return jsonify(id=topic.id,subject_id=topic.subject_id,name=topic.name,
                   description=topic.description,content_status=topic.content_status,lessons=[dict(id=x.id,title=x.title,content=x.content) for x in lessons])

@api.get("/topics/<topic_id>/questions")
def topic_questions(topic_id):
    rows = Question.query.filter_by(topic_id=topic_id,is_active=True).all()
    return jsonify(items=[dict(id=q.id,topic_id=q.topic_id,question_text=q.question_text,
      question_type=q.question_type,difficulty=q.difficulty,points=q.points,
      hint=q.hint,image_url=q.image_url,formulas=q.formulas,
      options=[dict(id=o.id,text=o.option_text) for o in QuestionOption.query.filter_by(question_id=q.id).order_by(QuestionOption.position)]) for q in rows])

def check_answer(question, submitted):
    key=QuestionAnswerKey.query.filter_by(question_id=question.id).first()
    if key is None:
        return False
    expected=key.answer
    def find_option(value):
        option=QuestionOption.query.filter_by(question_id=question.id,option_text=str(value)).first()
        if option is None and str(value).isdigit():
            option=QuestionOption.query.filter_by(question_id=question.id,id=int(value)).first()
        return option
    if question.question_type=="choice":
        option=find_option(submitted)
        return (option.option_text==str(expected)) if option else str(submitted)==str(expected)
    if question.question_type=="multi_choice":
        if not isinstance(submitted,list):return False
        chosen=[]
        for value in submitted:
            option=find_option(value)
            chosen.append(option.option_text if option else str(value))
        return sorted(chosen)==sorted(map(str,expected if isinstance(expected,list) else [expected]))
    if question.question_type=="numeric":
        try:
            tolerance=float(key.validator.split(":",1)[1]) if key.validator.startswith("numeric:") else 1e-6
            return abs(float(submitted)-float(expected))<=tolerance
        except (TypeError,ValueError):
            return False
    if question.question_type=="short_text":
        return isinstance(submitted,str) and submitted.strip().casefold()==str(expected).strip().casefold()
    return False

@api.post("/attempts")
@require_user
@limiter.limit("60 per minute")
def submit_attempt():
    data=request.get_json(silent=True) or {}
    key=request.headers.get("Idempotency-Key", "")
    qid, answer=data.get("question_id"), data.get("answer")
    if not key or len(key)>128 or not isinstance(qid,str) or answer is None:
        return jsonify(error="Нужны Idempotency-Key, вопрос и ответ"),400
    prior=SyncEvent.query.filter_by(user_id=g.user_id,event_key=key).first()
    if prior:
        return jsonify(prior.payload),200
    question=Question.query.filter_by(id=qid,is_active=True).first()
    if question is None:
        return jsonify(error="Вопрос не найден"),404
    correct=check_answer(question,answer)
    result={"question_id":qid,"is_correct":correct,"explanation":question.explanation,
            "xp_awarded":question.points if correct else 0}
    db.session.add(UserAnswer(user_id=g.user_id,question_id=qid,selected_answer=answer,is_correct=correct))
    db.session.add(SyncEvent(user_id=g.user_id,event_key=key,event_type="attempt",payload=result))
    if correct:
        db.session.add(XpEvent(user_id=g.user_id,amount=question.points,reason="practice",idempotency_key=key))
    topic=Topic.query.get(question.topic_id)
    subject=Subject.query.get(topic.subject_id) if topic else None
    activity={**result,"prompt":question.question_text,"subject":subject.name if subject else "",
        "topic":topic.name if topic else "","answer":answer,"verification":"server_checked"}
    db.session.add(UserActivity(user_id=g.user_id,event_key=key,event_type="attempt",payload=activity))
    db.session.commit()
    return jsonify(result),201

@api.post("/exams/submit")
@require_user
@limiter.limit("10 per minute")
def submit_exam():
    data=request.get_json(silent=True) or {}; key=request.headers.get("Idempotency-Key","")
    answers=data.get("answers")
    if not key or len(key)>100 or not isinstance(answers,list) or not 1<=len(answers)<=100:
        return jsonify(error="Передайте Idempotency-Key и список ответов длиной от 1 до 100"),400
    prior=SyncEvent.query.filter_by(user_id=g.user_id,event_key="exam:"+key).first()
    if prior:return jsonify(prior.payload),200
    details=[]; correct_count=0; total_points=0; earned_points=0
    for index,item in enumerate(answers):
        if not isinstance(item,dict) or not isinstance(item.get("question_id"),str) or "answer" not in item:
            return jsonify(error="Каждый ответ должен содержать question_id и answer"),400
        question=Question.query.filter_by(id=item["question_id"],is_active=True).first()
        if question is None:return jsonify(error="Вопрос не найден или снят с публикации"),404
        correct=check_answer(question,item["answer"]);correct_count+=int(correct);points=max(0,question.points);total_points+=points
        award=points if correct else 0;earned_points+=award
        details.append({"question_id":question.id,"answer":item["answer"],"is_correct":correct,"explanation":question.explanation,"xp_awarded":award})
        db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=item["answer"],is_correct=correct))
        if award:
            db.session.add(XpEvent(user_id=g.user_id,amount=award,reason="exam",idempotency_key=f"exam:{key}:{index}"[:128]))
    score=round(100*correct_count/len(answers),2)
    finished_at=datetime.now(timezone.utc)
    subject=str(data.get("subject",""))[:200]
    grade=grade_for(correct_count,len(answers))
    if grade>=3:
        earned_points+=50
        db.session.add(XpEvent(user_id=g.user_id,amount=50,reason="exam_pass",idempotency_key=("exam-pass:"+key)[:128]))
    result=ExamResult(user_id=g.user_id,score=score,total_questions=len(answers),correct_answers=correct_count,details=details,external_id="api:"+key,completed_at=finished_at)
    db.session.add(result)
    response={"idempotency_key":key,"score":score,"total_questions":len(answers),"correct_answers":correct_count,"xp_awarded":earned_points,"details":details}
    db.session.add(SyncEvent(user_id=g.user_id,event_key="exam:"+key,event_type="exam_submit",payload=response))
    db.session.add(UserActivity(user_id=g.user_id,event_key="exam:"+key,event_type="exam",payload={"score":score,"grade":grade,"total":len(answers),"correct":correct_count,"xp_awarded":earned_points,"results":details,"finished_at":finished_at.isoformat(),"subject":subject,"verification":"server_checked"}))
    db.session.commit();return jsonify(response),201

@api.get("/admin/users")
@require_admin
def admin_users():
    query=Profile.query
    role=request.args.get("role")
    if role in {"student","teacher","admin"}:query=query.filter_by(role=role)
    rows=query.order_by(Profile.created_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.id,email=x.email,username=x.username,role=x.role,is_active=x.is_active) for x in rows])

@api.get("/admin/users/<user_id>")
@require_admin
def admin_user_detail(user_id):
    user=Profile.query.get_or_404(user_id)
    xp=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=user_id).scalar())
    progress=UserProgress.query.filter_by(user_id=user_id).all()
    lesson_progress=UserLessonProgress.query.filter_by(user_id=user_id).order_by(UserLessonProgress.completed_at.desc()).all()
    settings=UserSetting.query.get(user_id)
    activity=UserActivity.query.filter_by(user_id=user_id).order_by(UserActivity.occurred_at.desc()).limit(200).all()
    exams=ExamResult.query.filter_by(user_id=user_id).order_by(ExamResult.completed_at.desc()).limit(100).all()
    attempts=HistoricalAttempt.query.filter_by(user_id=user_id).order_by(HistoricalAttempt.created_at.desc()).limit(100).all()
    mistakes=MistakeRecord.query.filter_by(user_id=user_id).order_by(MistakeRecord.created_at.desc()).limit(100).all()
    notes=Note.query.filter_by(user_id=user_id).order_by(Note.updated_at.desc()).limit(100).all()
    pet=UserPet.query.get(user_id)
    answers=UserAnswer.query.filter_by(user_id=user_id).order_by(UserAnswer.created_at.desc()).limit(200).all()
    earned=UserAchievement.query.filter_by(user_id=user_id).order_by(UserAchievement.earned_at.desc()).all()
    activity_count=UserActivity.query.filter_by(user_id=user_id).count()
    return jsonify(profile=dict(id=user.id,email=user.email,username=user.username,role=user.role,is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None),
        xp=xp,level=xp//100+1,pet=dict(type=pet.pet_type,name=pet.display_name,state=pet.state) if pet else dict(type=settings.pet if settings else "Луми",name="Луми",state={}),
        progress=[dict(subject_id=x.subject_id,topic_id=x.topic_id,progress=x.progress,completed=x.completed,updated_at=x.updated_at.isoformat()) for x in progress],
        completed_lessons=[dict(lesson_id=x.lesson_id,completed_at=x.completed_at.isoformat(),is_historical=x.is_historical) for x in lesson_progress],
        exams=[dict(id=x.id,score=x.score,total_questions=x.total_questions,correct_answers=x.correct_answers,completed_at=x.completed_at.isoformat()) for x in exams],
        attempts=[dict(id=x.source_id,subject=x.subject,topic=x.topic,prompt=x.prompt,answer=x.answer,verified=x.question_id is not None,is_historical=x.is_historical,created_at=x.created_at.isoformat()) for x in attempts],
        mistakes=[dict(id=x.source_id,subject=x.subject,topic=x.topic,prompt=x.prompt,answer=x.answer,resolved=x.resolved,status=x.status,times_missed=x.times_missed,last_review_answer=x.last_review_answer,created_at=x.created_at.isoformat()) for x in mistakes],
        notes=[dict(id=x.id,title=x.title,content=x.content,updated_at=x.updated_at.isoformat()) for x in notes],
        answers=[dict(id=x.id,question_id=x.question_id,answer=x.selected_answer,is_correct=x.is_correct,created_at=x.created_at.isoformat()) for x in answers],
        achievements=[dict(id=x.achievement_id,earned_at=x.earned_at.isoformat()) for x in earned],
        last_activity=activity[0].occurred_at.isoformat() if activity else None,
        sync_status=dict(last_server_event=activity[0].occurred_at.isoformat() if activity else None,accepted_event_count=activity_count),
        activity=[dict(id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in activity])

@api.get("/admin/users/<user_id>/activity")
@require_admin
def admin_user_activity(user_id):
    if not Profile.query.get(user_id):return jsonify(error="Пользователь не найден"),404
    query=UserActivity.query.filter_by(user_id=user_id)
    kind=request.args.get("type")
    if kind:query=query.filter_by(event_type=kind)
    after=request.args.get("after")
    before=request.args.get("before")
    if after:
        try:query=query.filter(UserActivity.occurred_at>=datetime.fromisoformat(after))
        except ValueError:return jsonify(error="Неверный формат даты after"),400
    if before:
        try:query=query.filter(UserActivity.occurred_at<=datetime.fromisoformat(before))
        except ValueError:return jsonify(error="Неверный формат даты before"),400
    rows=query.order_by(UserActivity.occurred_at.desc()).limit(500).all()
    return jsonify(items=[dict(id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in rows])

@api.patch("/admin/users/<user_id>")
@require_admin
def admin_update_user(user_id):
    user=Profile.query.get_or_404(user_id)
    data=request.get_json(silent=True) or {}
    if "role" in data and data["role"] not in {"student","teacher","admin"}:
        return jsonify(error="Недопустимая роль"),400
    if "is_active" in data and not isinstance(data["is_active"],bool):return jsonify(error="is_active должен быть логическим значением"),400
    if "role" in data: user.role=data["role"]
    if "is_active" in data: user.is_active=bool(data["is_active"])
    db.session.add(AuditLog(actor_id=g.user_id,action="update_user",target_type="profile",target_id=user_id))
    db.session.commit()
    return jsonify(id=user.id,role=user.role,is_active=user.is_active)

@api.post("/admin/questions")
@require_admin
def admin_create_question():
    data=request.get_json(silent=True) or {}
    required=("id","topic_id","question_text","answer_key")
    if any(field not in data or data[field] is None or data[field]=="" for field in required):
        return jsonify(error="Заполните идентификатор, тему, условие и правильный ответ"),400
    if data.get("question_type","choice") not in {"choice","multi_choice","numeric","short_text"}:
        return jsonify(error="Для этого типа задания нет серверного валидатора"),400
    if data.get("difficulty","medium") not in {"easy","medium","hard"}:
        return jsonify(error="Неизвестный уровень сложности"),400
    if not db.session.get(Topic,str(data["topic_id"])):return jsonify(error="Тема не найдена"),404
    if db.session.get(Question,str(data["id"])):return jsonify(error="Вопрос с таким ID уже существует"),409
    item=Question(id=str(data["id"]),topic_id=str(data["topic_id"]),
        question_text=str(data["question_text"]).strip(),
        question_type=str(data.get("question_type","choice")),
        difficulty=str(data.get("difficulty","medium")),explanation=str(data.get("explanation","")),
        hint=str(data.get("hint","")),image_url=data.get("image_url"),formulas=data.get("formulas",[]),
        points=max(0,min(100,int(data.get("points",1)))),is_active=bool(data.get("is_active",False)),created_by=g.user_id)
    options=data.get("options",[])
    if not isinstance(options,list) or any(not isinstance(x,str) or len(x)>1000 for x in options):
        return jsonify(error="Варианты ответа заданы неверно"),400
    if item.question_type in {"choice","multi_choice"} and not options:
        return jsonify(error="Для выбора ответа добавьте варианты"),400
    answer_key=data["answer_key"]
    if item.question_type=="choice" and not isinstance(answer_key,str):return jsonify(error="Ключ одиночного выбора должен быть текстом варианта"),400
    if item.question_type=="choice" and isinstance(answer_key,list):return jsonify(error="Для одиночного выбора укажите один правильный вариант"),400
    if item.question_type=="multi_choice" and (not isinstance(answer_key,list) or not answer_key or any(not isinstance(x,str) for x in answer_key)):return jsonify(error="Для множественного выбора укажите список правильных вариантов"),400
    expected=answer_key if isinstance(answer_key,list) else [answer_key]
    if item.question_type in {"choice","multi_choice"} and (not expected or any(str(x) not in options for x in expected)):
        return jsonify(error="Ключ ответа должен содержать текст одного или нескольких вариантов"),400
    if item.question_type=="numeric":
        if isinstance(answer_key,bool):return jsonify(error="Для числового задания ключ должен быть числом"),400
        try:float(data["answer_key"])
        except (TypeError,ValueError):return jsonify(error="Для числового задания ключ должен быть числом"),400
    if item.question_type=="short_text" and not isinstance(answer_key,str):return jsonify(error="Ключ короткого ответа должен быть текстом"),400
    db.session.add(item)
    db.session.add(QuestionAnswerKey(question_id=item.id,answer=data["answer_key"],validator="builtin"))
    for index,value in enumerate(options):
        db.session.add(QuestionOption(question_id=item.id,option_text=value,position=index))
    db.session.add(AuditLog(actor_id=g.user_id,action="create_question",target_type="question",target_id=item.id))
    db.session.commit()
    return jsonify(id=item.id,is_active=item.is_active),201

@api.patch("/admin/questions/<question_id>")
@require_admin
def admin_update_question(question_id):
    item=Question.query.get_or_404(question_id)
    data=request.get_json(silent=True) or {}
    next_type=data.get("question_type",item.question_type)
    if next_type not in {"choice","multi_choice","numeric","short_text"}:
        return jsonify(error="Для этого типа задания нет серверного валидатора"),400
    if data.get("is_active") is True and not ("answer_key" in data or QuestionAnswerKey.query.get(item.id)):
        return jsonify(error="Нельзя публиковать вопрос без серверного ключа ответа"),400
    if "topic_id" in data and not db.session.get(Topic,str(data["topic_id"])):return jsonify(error="Тема не найдена"),404
    for field,limit in (("question_text",10000),("explanation",20000),("hint",5000)):
        if field in data and (not isinstance(data[field],str) or len(data[field])>limit):return jsonify(error=f"Поле {field} должно быть текстом до {limit} символов"),400
    if "image_url" in data and data["image_url"] is not None and (not isinstance(data["image_url"],str) or len(data["image_url"])>2048):return jsonify(error="Некорректная ссылка изображения"),400
    if "difficulty" in data and data["difficulty"] not in {"easy","medium","hard"}:return jsonify(error="Неизвестный уровень сложности"),400
    if "is_active" in data and not isinstance(data["is_active"],bool):return jsonify(error="is_active должен быть логическим значением"),400
    if "points" in data:
        try:
            if isinstance(data["points"],bool):raise ValueError
            data["points"]=max(0,min(100,int(data["points"])))
        except (TypeError,ValueError):return jsonify(error="XP должен быть целым числом от 0 до 100"),400
    if "formulas" in data and not isinstance(data["formulas"],list):return jsonify(error="Формулы должны быть списком"),400
    if "options" in data and (not isinstance(data["options"],list) or any(not isinstance(x,str) or len(x)>1000 for x in data["options"])):
        return jsonify(error="Варианты ответа заданы неверно"),400
    if next_type=="choice" and isinstance(data.get("answer_key"),list):return jsonify(error="Для одиночного выбора укажите один правильный вариант"),400
    if next_type=="choice" and "answer_key" in data and not isinstance(data["answer_key"],str):return jsonify(error="Ключ одиночного выбора должен быть текстом варианта"),400
    if next_type=="multi_choice" and "answer_key" in data and (not isinstance(data["answer_key"],list) or not data["answer_key"] or any(not isinstance(x,str) for x in data["answer_key"])):return jsonify(error="Для множественного выбора укажите список правильных вариантов"),400
    key_value=data.get("answer_key")
    if key_value is None:
        saved_key=QuestionAnswerKey.query.get(item.id);key_value=saved_key.answer if saved_key else None
    if next_type=="choice" and (data.get("is_active") is True or "answer_key" in data) and not isinstance(key_value,str):return jsonify(error="Ключ одиночного выбора должен быть текстом варианта"),400
    if next_type=="multi_choice" and (data.get("is_active") is True or "answer_key" in data) and (not isinstance(key_value,list) or not key_value or any(not isinstance(x,str) for x in key_value)):return jsonify(error="Для множественного выбора укажите список правильных вариантов"),400
    if next_type=="numeric" and (data.get("is_active") is True or "answer_key" in data):
        if isinstance(key_value,bool):return jsonify(error="Для числового задания ключ должен быть числом"),400
        try:float(key_value)
        except (TypeError,ValueError):return jsonify(error="Для числового задания ключ должен быть числом"),400
    if next_type=="short_text" and (data.get("is_active") is True or "answer_key" in data) and not isinstance(key_value,str):return jsonify(error="Ключ короткого ответа должен быть текстом"),400
    if next_type in {"choice","multi_choice"} and (data.get("is_active") is True or (item.is_active and ("answer_key" in data or "options" in data))):
        new_options=data.get("options")
        existing=[x.option_text for x in QuestionOption.query.filter_by(question_id=item.id).all()]
        choices=new_options if isinstance(new_options,list) else existing
        expected=key_value if isinstance(key_value,list) else [key_value]
        if not choices or any(str(v) not in choices for v in expected):return jsonify(error="Для публикации нужен список вариантов и совпадающий ключ ответа"),400
    allowed={"question_text","question_type","difficulty","explanation","points","is_active","topic_id","hint","image_url","formulas"}
    for field in allowed.intersection(data):
        setattr(item,field,data[field])
    if "answer_key" in data:
        key=QuestionAnswerKey.query.get(item.id)
        if key is None:
            key=QuestionAnswerKey(question_id=item.id)
        key.answer=data["answer_key"]
        db.session.add(key)
    if "options" in data:
        options=data["options"]
        if not isinstance(options,list) or any(not isinstance(x,str) or len(x)>1000 for x in options):
            return jsonify(error="Варианты ответа заданы неверно"),400
        QuestionOption.query.filter_by(question_id=item.id).delete()
        for index,value in enumerate(options):
            db.session.add(QuestionOption(question_id=item.id,option_text=value,position=index))
    if "hint" in data:
        if not isinstance(data["hint"],str):return jsonify(error="Подсказка должна быть текстом"),400
        item.hint=data["hint"][:5000]
    if "image_url" in data:item.image_url=data["image_url"]
    if "formulas" in data:item.formulas=data["formulas"]
    db.session.add(AuditLog(actor_id=g.user_id,action="update_question",target_type="question",target_id=item.id))
    db.session.commit()
    return jsonify(id=item.id,is_active=item.is_active)

@api.delete("/admin/questions/<question_id>")
@require_admin
def admin_delete_question(question_id):
    item=Question.query.get_or_404(question_id)
    db.session.add(AuditLog(actor_id=g.user_id,action="delete_question",target_type="question",target_id=item.id))
    used=UserAnswer.query.filter_by(question_id=item.id).first() or HistoricalAttempt.query.filter_by(question_id=item.id).first()
    if used:
        item.is_active=False
        db.session.commit()
        return jsonify(id=question_id,archived=True),200
    QuestionOption.query.filter_by(question_id=item.id).delete()
    QuestionAnswerKey.query.filter_by(question_id=item.id).delete()
    db.session.delete(item);db.session.commit()
    return jsonify(id=question_id,deleted=True),200

@api.get("/admin/subjects")
@require_admin
def admin_subjects():
    return jsonify(items=[dict(id=x.id,name=x.name,description=x.description,position=x.position,is_active=x.is_active) for x in Subject.query.order_by(Subject.position)])

@api.get("/admin/topics")
@require_admin
def admin_topics():
    query=Topic.query
    subject_id=request.args.get("subject_id")
    if subject_id:query=query.filter_by(subject_id=subject_id)
    rows=query.order_by(Topic.subject_id,Topic.position).all()
    return jsonify(items=[dict(id=x.id,subject_id=x.subject_id,name=x.name,description=x.description,position=x.position,is_active=x.is_active,content_status=x.content_status) for x in rows])

@api.get("/admin/lessons")
@require_admin
def admin_lessons():
    query=Lesson.query
    topic_id=request.args.get("topic_id")
    if topic_id:query=query.filter_by(topic_id=topic_id)
    rows=query.order_by(Lesson.topic_id,Lesson.position).all()
    return jsonify(items=[dict(id=x.id,topic_id=x.topic_id,title=x.title,content=x.content,position=x.position,is_published=x.is_published,content_status=x.content_status) for x in rows])

@api.get("/admin/questions")
@require_admin
def admin_questions():
    rows=Question.query.order_by(Question.topic_id,Question.id).limit(1000).all()
    items=[]
    for x in rows:
        key=QuestionAnswerKey.query.filter_by(question_id=x.id).first()
        items.append(dict(id=x.id,topic_id=x.topic_id,question_text=x.question_text,question_type=x.question_type,difficulty=x.difficulty,
            explanation=x.explanation,hint=x.hint,image_url=x.image_url,formulas=x.formulas,points=x.points,is_active=x.is_active,
            answer_key=key.answer if key else None,options=[o.option_text for o in QuestionOption.query.filter_by(question_id=x.id).order_by(QuestionOption.position)]))
    return jsonify(items=items)

@api.post("/admin/subjects")
@require_admin
def admin_create_subject():
    data=request.get_json(silent=True) or {}
    if not data.get("id") or not data.get("name"):
        return jsonify(error="ID и название обязательны"),400
    if db.session.get(Subject,str(data["id"])):
        return jsonify(error="Дисциплина с таким ID уже существует"),409
    row=Subject(id=str(data["id"]),name=str(data["name"]),description=str(data.get("description","")),position=int(data.get("position",0)))
    db.session.add(row); db.session.add(AuditLog(actor_id=g.user_id,action="create_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return jsonify(id=row.id,name=row.name),201

@api.patch("/admin/subjects/<subject_id>")
@require_admin
def admin_update_subject(subject_id):
    row=Subject.query.get_or_404(subject_id); data=request.get_json(silent=True) or {}
    for field in ("name","description","position","is_active"):
        if field in data:setattr(row,field,data[field])
    db.session.add(AuditLog(actor_id=g.user_id,action="update_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return jsonify(id=row.id,name=row.name)

@api.delete("/admin/subjects/<subject_id>")
@require_admin
def admin_delete_subject(subject_id):
    row=Subject.query.get_or_404(subject_id); row.is_active=False
    db.session.add(AuditLog(actor_id=g.user_id,action="deactivate_subject",target_type="subject",target_id=row.id)); db.session.commit()
    return "",204

@api.post("/admin/topics")
@require_admin
def admin_create_topic():
    data=request.get_json(silent=True) or {}
    if not data.get("id") or not data.get("subject_id") or not data.get("name"):
        return jsonify(error="ID, дисциплина и название обязательны"),400
    if not db.session.get(Subject,data["subject_id"]):return jsonify(error="Дисциплина не найдена"),404
    if db.session.get(Topic,str(data["id"])):return jsonify(error="Тема с таким ID уже существует"),409
    row=Topic(id=str(data["id"]),subject_id=data["subject_id"],name=data["name"],description=data.get("description",""),position=int(data.get("position",0)),is_active=bool(data.get("is_active",True)))
    db.session.add(row);db.session.add(AuditLog(actor_id=g.user_id,action="create_topic",target_type="topic",target_id=row.id));db.session.commit();return jsonify(id=row.id),201

@api.patch("/admin/topics/<topic_id>")
@require_admin
def admin_update_topic(topic_id):
    row=Topic.query.get_or_404(topic_id); data=request.get_json(silent=True) or {}
    if "subject_id" in data and not db.session.get(Subject,data["subject_id"]):return jsonify(error="Дисциплина не найдена"),404
    for field in ("subject_id","name","description","position","is_active"):
        if field in data:setattr(row,field,data[field])
    db.session.add(AuditLog(actor_id=g.user_id,action="update_topic",target_type="topic",target_id=row.id));db.session.commit();return jsonify(id=row.id)

@api.delete("/admin/topics/<topic_id>")
@require_admin
def admin_delete_topic(topic_id):
    row=Topic.query.get_or_404(topic_id);row.is_active=False
    db.session.add(AuditLog(actor_id=g.user_id,action="deactivate_topic",target_type="topic",target_id=row.id));db.session.commit();return "",204

@api.post("/admin/lessons")
@require_admin
def admin_create_lesson():
    data=request.get_json(silent=True) or {}
    if not data.get("id") or not data.get("topic_id") or not data.get("title"):
        return jsonify(error="ID, тема и заголовок обязательны"),400
    if not db.session.get(Topic,data["topic_id"]):return jsonify(error="Тема не найдена"),404
    content=data.get("content",{})
    if not isinstance(content,dict):return jsonify(error="Содержимое урока должно быть JSON-объектом"),400
    status=content.get("status","partial")
    if status not in {"complete","partial","missing"}:status="partial"
    if not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>240:return jsonify(error="Заголовок урока должен содержать до 240 символов"),400
    if not isinstance(data.get("is_published",False),bool):return jsonify(error="is_published должен быть логическим значением"),400
    if data.get("is_published") and status=="missing":return jsonify(error="Нельзя публиковать урок без учебного содержимого"),400
    if db.session.get(Lesson,str(data["id"])):return jsonify(error="Урок с таким ID уже существует"),409
    row=Lesson(id=data["id"],topic_id=data["topic_id"],title=data["title"],content=content,content_status=status,position=int(data.get("position",0)),is_published=bool(data.get("is_published",False)))
    topic=db.session.get(Topic,row.topic_id);topic.content_status=status
    db.session.add(row);db.session.add(AuditLog(actor_id=g.user_id,action="create_lesson",target_type="lesson",target_id=row.id));db.session.commit();return jsonify(id=row.id),201

@api.patch("/admin/lessons/<lesson_id>")
@require_admin
def admin_update_lesson(lesson_id):
    row=Lesson.query.get_or_404(lesson_id); data=request.get_json(silent=True) or {}
    old_topic_id=row.topic_id
    if "topic_id" in data and not db.session.get(Topic,str(data["topic_id"])):return jsonify(error="Тема не найдена"),404
    if "title" in data and (not isinstance(data["title"],str) or not data["title"].strip() or len(data["title"])>240):return jsonify(error="Заголовок урока должен содержать до 240 символов"),400
    if "is_published" in data and not isinstance(data["is_published"],bool):return jsonify(error="is_published должен быть логическим значением"),400
    if "position" in data:
        try:data["position"]=int(data["position"])
        except (TypeError,ValueError):return jsonify(error="Позиция должна быть целым числом"),400
    if "topic_id" in data:row.topic_id=str(data["topic_id"])
    for field in ("title","position","is_published"):
        if field in data:setattr(row,field,data[field])
    if "content" in data:
        if not isinstance(data["content"],dict):return jsonify(error="Содержимое урока должно быть JSON-объектом"),400
        row.content=data["content"]
        if data["content"].get("status") in {"complete","partial","missing"}:row.content_status=data["content"]["status"]
    if data.get("is_published",row.is_published) and row.content_status=="missing":return jsonify(error="Нельзя публиковать урок без учебного содержимого"),400
    topic=db.session.get(Topic,row.topic_id)
    if topic and row.content_status in {"complete","partial"}:topic.content_status=row.content_status
    if old_topic_id!=row.topic_id:
        old_topic=db.session.get(Topic,old_topic_id)
        if old_topic and not Lesson.query.filter(Lesson.topic_id==old_topic_id,Lesson.id!=lesson_id).first():old_topic.content_status="missing"
    db.session.add(AuditLog(actor_id=g.user_id,action="update_lesson",target_type="lesson",target_id=row.id));db.session.commit();return jsonify(id=row.id,is_published=row.is_published,content_status=row.content_status)

@api.delete("/admin/lessons/<lesson_id>")
@require_admin
def admin_delete_lesson(lesson_id):
    row=Lesson.query.get_or_404(lesson_id)
    topic=db.session.get(Topic,row.topic_id)
    db.session.add(AuditLog(actor_id=g.user_id,action="delete_lesson",target_type="lesson",target_id=row.id))
    db.session.delete(row)
    if topic and not Lesson.query.filter(Lesson.topic_id==topic.id,Lesson.id!=lesson_id).first():topic.content_status="missing"
    db.session.commit();return "",204

@api.post("/sync/push")
@require_user
@limiter.limit("120 per minute")
def sync_push():
    data=request.get_json(silent=True) or {}
    events=data.get("events",[])
    if not isinstance(events,list) or len(events)>100:
        return jsonify(error="Пакет должен содержать не более 100 событий"),400
    applied=[]
    receipts={}
    note_mappings=[]
    for event in events:
        if not isinstance(event,dict) or not isinstance(event.get("id"),str):
            continue
        previous=SyncEvent.query.filter_by(user_id=g.user_id,event_key=event["id"]).first()
        if previous:
            applied.append(event["id"])
            receipts[event["id"]]={"type":previous.event_type,"payload":previous.payload}
            previous_payload=event.get("payload") or {}
            device_id=str(previous_payload.get("device_id",""))
            local_id=str(previous_payload.get("id", ""))
            if previous.event_type=="note" and not previous_payload.get("deleted") and local_id.isdigit() and device_id:
                saved=Note.query.filter_by(user_id=g.user_id,client_id=f"desktop:{device_id}:{local_id}").first()
                if saved:note_mappings.append({"event_id":event["id"],"local_id":int(local_id),"cloud_id":saved.id})
            continue
        kind,payload=event.get("type"),event.get("payload",{})
        if not isinstance(payload,dict):
            continue
        if kind=="progress" and isinstance(payload,dict):
            source_subject,source_topic=payload.get("subject_id"),payload.get("topic_id")
            if not source_subject or not source_topic:
                continue
            subject=Subject.query.filter((Subject.id==str(source_subject))|(Subject.name==str(source_subject))).first()
            topic_query=Topic.query.filter((Topic.id==str(source_topic))|(Topic.name==str(source_topic)))
            if subject:topic_query=topic_query.filter(Topic.subject_id==subject.id)
            topic=topic_query.first()
            if not subject or not topic or topic.subject_id!=subject.id:
                normalized={"subject_id":str(source_subject),"topic_id":str(source_topic),"verification":"catalog_reference_missing","xp_approved":0}
            else:
                subject_id,topic_id=subject.id,topic.id
                row=UserProgress.query.filter_by(user_id=g.user_id,subject_id=subject_id,topic_id=topic_id).first()
                if row is None:
                    row=UserProgress(user_id=g.user_id,subject_id=subject_id,topic_id=topic_id)
                    db.session.add(row)
                was_completed=bool(row.completed)
                try:requested_progress=float(payload.get("progress",0))
                except (TypeError,ValueError):requested_progress=0
                if row.updated_at is None or event.get("created_at","") >= row.updated_at.isoformat():
                    row.progress=max(0,min(100,requested_progress))
                    row.completed=payload.get("completed") is True
                    row.updated_at=datetime.now(timezone.utc)
                can_reward=bool(topic.is_active and subject.is_active and Lesson.query.filter_by(topic_id=topic.id,is_published=True).first())
                awarded=20 if row.completed and not was_completed and can_reward else 0
                if awarded:
                    bonus_key=f"topic-complete:{subject_id}:{topic_id}"[:128]
                    if not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=bonus_key).first():
                        db.session.add(XpEvent(user_id=g.user_id,amount=awarded,reason="topic_complete",idempotency_key=bonus_key))
                    else:awarded=0
                normalized={**payload,"subject_id":subject_id,"topic_id":topic_id,"xp_approved":awarded}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="progress",payload=normalized))
        elif kind=="topic_reset":
            source_subject,source_topic=str(payload.get("subject_id","")),str(payload.get("topic_id",""))
            subject=Subject.query.filter((Subject.id==source_subject)|(Subject.name==source_subject)).first()
            topic=(Topic.query.filter(Topic.subject_id==subject.id)
                .filter((Topic.id==source_topic)|(Topic.name==source_topic)).first()) if subject else None
            if topic:
                UserProgress.query.filter_by(user_id=g.user_id,subject_id=topic.subject_id,topic_id=topic.id).delete()
                topic_lesson_ids=[row[0] for row in db.session.query(Lesson.id).filter_by(topic_id=topic.id).all()]
                if topic_lesson_ids:
                    UserLessonProgress.query.filter(UserLessonProgress.user_id==g.user_id,
                        UserLessonProgress.lesson_id.in_(topic_lesson_ids)).delete(synchronize_session=False)
                question_ids=[q.id for q in Question.query.filter_by(topic_id=topic.id).all()]
                if question_ids:UserAnswer.query.filter(UserAnswer.user_id==g.user_id,UserAnswer.question_id.in_(question_ids)).delete(synchronize_session=False)
                HistoricalAttempt.query.filter_by(user_id=g.user_id,subject=source_subject,topic=source_topic).delete(synchronize_session=False)
                MistakeRecord.query.filter_by(user_id=g.user_id,subject=source_subject,topic=source_topic).delete(synchronize_session=False)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload={
                "subject_id":source_subject,"topic_id":source_topic,
                "lesson_ids":topic_lesson_ids if topic else [],"deleted":True}))
        elif kind=="attempt" and isinstance(payload,dict):
            question=None
            if payload.get("question_id"):
                question=Question.query.filter_by(id=payload.get("question_id"),is_active=True).first()
            if question:
                answer=payload.get("answer")
                correct=check_answer(question,answer)
                db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=answer,is_correct=correct))
                if correct:
                    db.session.add(XpEvent(user_id=g.user_id,amount=question.points,reason="practice",idempotency_key=event["id"]))
                payload={**payload,"is_correct":correct,"xp_approved":question.points if correct else 0,"verification":"server_checked"}
                db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="attempt",payload=payload))
            else:
                # Legacy/Desktop prompts may not map to a published bank question.
                # Keep the attempt in normalized history, but never trust the local
                # correctness or expected-answer fields and never award XP for it.
                stored={k:v for k,v in payload.items() if k not in {"expected","is_correct","correct","xp","xp_awarded"}}
                stored["verification"]="historical_or_unmatched"
                source_id="desktop:"+event["id"]
                if not HistoricalAttempt.query.filter_by(user_id=g.user_id,source_id=source_id).first():
                    db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=source_id,
                        subject=str(payload.get("subject",""))[:200],topic=str(payload.get("topic",""))[:200],
                        prompt=str(payload.get("prompt",""))[:10000],answer=str(payload.get("answer",""))[:10000],
                        expected="",locally_correct=False,is_historical=False))
                payload=stored
                db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type="attempt",payload=stored))
        elif kind=="profile":
            user=Profile.query.get(g.user_id)
            if user is None:
                user=Profile(id=g.user_id,email=g.user_email); db.session.add(user)
            # Nicknames are changed only through PATCH /me, which checks uniqueness.
            if isinstance(payload.get("mode"),str):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.preferences={**(setting.preferences or {}),"desktop_mode":payload["mode"][:80]}
                db.session.add(setting)
            if isinstance(payload.get("pet"),str):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.pet=payload["pet"][:80];db.session.add(setting)
                pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet.pet_type=payload["pet"][:80];pet.display_name=payload["pet"][:80];db.session.add(pet)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="settings":
            setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
            if isinstance(payload.get("pet"),str):setting.pet=payload["pet"][:80]
            if isinstance(payload.get("preferences"),dict):setting.preferences=payload["preferences"]
            db.session.add(setting)
            if isinstance(payload.get("pet"),str) or isinstance(payload.get("pet_state"),dict):
                pet=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                if isinstance(payload.get("pet"),str):pet.pet_type=payload["pet"][:80]
                if isinstance(payload.get("pet_name"),str):pet.display_name=payload["pet_name"][:80]
                if isinstance(payload.get("pet_state"),dict):pet.state=payload["pet_state"]
                db.session.add(pet)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="exam":
            external_id="desktop:"+event["id"]
            if not ExamResult.query.filter_by(user_id=g.user_id,external_id=external_id).first():
                source_details=payload.get("results",[]);source_details=source_details if isinstance(source_details,list) else []
                verified_details=[];verified_total=0;verified_correct=0;earned=0;all_verified=bool(source_details)
                for index,detail in enumerate(source_details):
                    if not isinstance(detail,dict):all_verified=False;continue
                    question=Question.query.filter_by(id=detail.get("question_id"),is_active=True).first() if isinstance(detail.get("question_id"),str) else None
                    if question is None or "answer" not in detail:
                        all_verified=False
                        verified_details.append({k:v for k,v in detail.items() if k not in {"expected","correct","is_correct","xp"}}|{"verification":"offline_unverified"})
                        continue
                    correct=check_answer(question,detail["answer"]);verified_total+=1;verified_correct+=int(correct)
                    verified_details.append({"question_id":question.id,"answer":detail["answer"],"is_correct":correct,"explanation":question.explanation,"verification":"server_checked"})
                    db.session.add(UserAnswer(user_id=g.user_id,question_id=question.id,selected_answer=detail["answer"],is_correct=correct))
                    if correct:
                        points=max(0,question.points);earned+=points
                        db.session.add(XpEvent(user_id=g.user_id,amount=points,reason="exam_answer",idempotency_key=f"exam:{event['id']}:{index}"[:128]))
                grade=grade_for(verified_correct,verified_total) if verified_total else 0
                score=round(100*verified_correct/verified_total,2) if verified_total else 0
                if all_verified and grade>=3:
                    earned+=50
                    db.session.add(XpEvent(user_id=g.user_id,amount=50,reason="exam_pass",idempotency_key=("exam-pass:"+event["id"])[:128]))
                try:
                    result=ExamResult(user_id=g.user_id,external_id=external_id,score=score,
                        total_questions=len(source_details),correct_answers=verified_correct,
                        details=verified_details,is_historical=not all_verified)
                except (TypeError,ValueError):continue
                db.session.add(result)
                payload={"local_id":payload.get("local_id"),"score":score,"grade":grade,"total":result.total_questions,"correct":verified_correct,"xp_awarded":earned,
                    "subject":str(payload.get("subject",""))[:200],"finished_at":payload.get("finished_at"),"results":verified_details,
                    "verification":"server_checked" if all_verified else "partially_or_fully_unverified"}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="note":
            cloud_id=payload.get("cloud_id")
            device_id=str(payload.get("device_id",""))
            device_id=device_id if len(device_id)<=64 and all(ch.isalnum() or ch in "-_" for ch in device_id) else ""
            client_id=("desktop:"+device_id+":" if device_id else "desktop:")+str(payload.get("id",event["id"]))[:100]
            note=Note.query.filter_by(id=int(cloud_id),user_id=g.user_id).first() if str(cloud_id or "").isdigit() else Note.query.filter_by(user_id=g.user_id,client_id=client_id).first()
            if payload.get("deleted"):
                if note:
                    db.session.delete(note)
            elif isinstance(payload.get("title"),str) and isinstance(payload.get("content"),str):
                if note is None:note=Note(user_id=g.user_id,client_id=client_id,title=payload["title"][:200],content=payload["content"][:50000])
                else:note.title=payload["title"][:200];note.content=payload["content"][:50000]
                db.session.add(note)
            if note:db.session.flush()
            payload={**payload,"id":note.id if note else (int(cloud_id) if str(cloud_id or "").isdigit() else payload.get("id")),"client_id":note.client_id if note else client_id}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
            device_id=str(event.get("payload",{}).get("device_id",""))
            local_id=str(event.get("payload",{}).get("id", ""))
            if note and not payload.get("deleted") and local_id.isdigit() and device_id:
                note_mappings.append({"event_id":event["id"],"local_id":int(local_id),"cloud_id":note.id})
        elif kind=="mistake":
            source_id="desktop:"+str(payload.get("id",event["id"]))[:140]
            mistake=MistakeRecord.query.filter_by(user_id=g.user_id,source_id=source_id).first()
            if mistake is None:mistake=MistakeRecord(user_id=g.user_id,source_id=source_id,is_historical=False)
            mistake.subject=str(payload.get("subject",""))[:200];mistake.topic=str(payload.get("topic",""))[:200]
            mistake.prompt=str(payload.get("prompt",""))[:10000];mistake.answer=str(payload.get("answer",""))[:10000]
            state=payload.get("status")
            if state not in {"open","later","resolved"}:state="resolved" if payload.get("resolved") else "open"
            mistake.status=state;mistake.resolved=state=="resolved"
            try:mistake.times_missed=max(1,int(payload.get("times_missed",mistake.times_missed or 1)))
            except (TypeError,ValueError):pass
            if isinstance(payload.get("last_review_answer"),str):mistake.last_review_answer=payload["last_review_answer"][:10000]
            mistake.is_historical=False;db.session.add(mistake)
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind=="lesson_complete":
            lesson_id=payload.get("lesson_id")
            lesson=Lesson.query.filter_by(id=lesson_id,is_published=True).first() if isinstance(lesson_id,str) else None
            if lesson is None:
                payload={"lesson_id":str(lesson_id or "")[:160],"completed":False,"verification":"lesson_unavailable"}
            else:
                row=UserLessonProgress.query.filter_by(user_id=g.user_id,lesson_id=lesson.id).first()
                if row is None:
                    row=UserLessonProgress(user_id=g.user_id,lesson_id=lesson.id,is_historical=False)
                    db.session.add(row)
                payload={"lesson_id":lesson.id,"completed":True,"is_historical":False,"completed_at":row.completed_at.isoformat()}
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=payload))
        elif kind in {"xp","achievement","lesson_complete","activity"}:
            # Client-supplied XP and achievement grants are informational only.
            safe_payload={k:v for k,v in payload.items() if k not in {"amount","xp","xp_awarded","achievement_id"}}
            payload=safe_payload
            db.session.add(UserActivity(user_id=g.user_id,event_key=event["id"],event_type=kind,payload=safe_payload))
        else:
            continue
        db.session.add(SyncEvent(user_id=g.user_id,event_key=event["id"],event_type=kind or "unknown",payload=payload))
        applied.append(event["id"])
        receipts[event["id"]]={"type":kind,"payload":payload}
    db.session.commit()
    balance=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=g.user_id).scalar())
    return jsonify(applied=applied,receipts=receipts,note_mappings=note_mappings,xp=balance)

@api.get("/sync/pull")
@require_user
def sync_pull():
    rows=UserProgress.query.filter_by(user_id=g.user_id).all()
    try:cursor=max(0,int(request.args.get("after",0)))
    except ValueError:return jsonify(error="Курсор синхронизации должен быть числом"),400
    activities=UserActivity.query.filter(UserActivity.user_id==g.user_id,UserActivity.id>cursor).order_by(UserActivity.id.asc()).limit(500).all()
    lesson_rows=UserLessonProgress.query.filter_by(user_id=g.user_id).all()
    user=Profile.query.get(g.user_id)
    return jsonify(profile=dict(id=user.id,email=user.email,username=user.username,avatar_url=user.avatar_url,
            role=user.role,is_active=user.is_active,created_at=user.created_at.isoformat() if user.created_at else None),
        progress=[dict(subject_id=x.subject_id,topic_id=x.topic_id,progress=x.progress,completed=x.completed,updated_at=x.updated_at.isoformat()) for x in rows],
        lessons=[dict(lesson_id=x.lesson_id,completed_at=x.completed_at.isoformat(),is_historical=x.is_historical) for x in lesson_rows],
        xp=int(db.session.query(db.func.coalesce(db.func.sum(XpEvent.amount),0)).filter_by(user_id=g.user_id).scalar()),
        settings=(lambda x,p: {"pet":x.pet if x else (p.pet_type if p else "Луми"),"pet_name":p.display_name if p else "Луми","pet_state":p.state if p else {},"preferences":x.preferences if x else {}})(UserSetting.query.get(g.user_id),UserPet.query.get(g.user_id)),
          activities=[dict(cursor=x.id,id=x.event_key,type=x.event_type,payload=x.payload,occurred_at=x.occurred_at.isoformat()) for x in activities],
          next_cursor=max([cursor]+[x.id for x in activities]))

@api.post("/sync/import-history")
@require_user
@limiter.limit("10 per hour")
def import_history():
    data=request.get_json(silent=True) or {}
    records=data.get("records")
    if not isinstance(records,list) or len(records)>500:
        return jsonify(error="Передайте до 500 исторических записей"),400
    source_hash=data.get("source_hash")
    if not isinstance(source_hash,str) or len(source_hash)!=64:
        return jsonify(error="Передайте SHA-256 исходной SQLite"),400
    marker=HistoricalImport.query.filter_by(user_id=g.user_id,source_hash=source_hash).first()
    if marker:
        return jsonify(imported=0,duplicates=len(records),already_imported=True),200
    if Profile.query.get(g.user_id) is None:
        db.session.add(Profile(id=g.user_id,email=g.user_email))
    imported=0
    for record in records:
        if not isinstance(record,dict) or not isinstance(record.get("id"),str) or not isinstance(record.get("type"),str):
            continue
        key="legacy:"+record["id"]
        if UserActivity.query.filter_by(user_id=g.user_id,event_key=key).first():
            continue
        payload=record.get("payload",{})
        if not isinstance(payload,dict):continue
        kind=record["type"]
        if kind=="profile":
            user=Profile.query.get(g.user_id) or Profile(id=g.user_id,email=g.user_email)
            db.session.add(user)
            if payload.get("mode"):
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.preferences={**(setting.preferences or {}),"desktop_mode":str(payload["mode"])[:80]}
                db.session.add(setting)
            pet=payload.get("pet")
            if pet:
                setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
                setting.pet=str(pet)[:80]; db.session.add(setting)
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.pet_type=str(pet)[:80];pet_row.display_name=str(pet)[:80]
                db.session.add(pet_row)
            historical_xp=max(0,int(payload.get("xp",0)))
            balance_key="legacy-balance:v1"
            if historical_xp and not XpEvent.query.filter_by(user_id=g.user_id,idempotency_key=balance_key).first():
                db.session.add(XpEvent(user_id=g.user_id,amount=historical_xp,reason="legacy_balance",idempotency_key=balance_key,is_historical=True))
        elif kind=="progress":
            subject=str(payload.get("subject","")); topic=str(payload.get("topic",""))
            sid=stable_id(subject); tid=stable_id(topic)
            subject_row=Subject.query.filter_by(id=sid).first()
            topic_row=Topic.query.filter_by(id=tid,subject_id=sid).first()
            if subject_row and topic_row:
                row=UserProgress.query.filter_by(user_id=g.user_id,subject_id=sid,topic_id=tid).first()
                if row is None:row=UserProgress(user_id=g.user_id,subject_id=sid,topic_id=tid)
                try:attempts=max(0,int(payload.get("attempts",0))); correct=max(0,int(payload.get("correct",0)))
                except (TypeError,ValueError):attempts=correct=0
                row.progress=max(row.progress or 0,100 if payload.get("completed") else (100*correct/attempts if attempts else 0))
                row.completed=bool(row.completed or payload.get("completed")); db.session.add(row)
            else:payload={**payload,"verification":"catalog_reference_missing"}
        elif kind=="attempts":
            attempt=HistoricalAttempt(user_id=g.user_id,source_id=key,subject=str(payload.get("subject","")),topic=str(payload.get("topic","")),
                prompt=str(payload.get("prompt","")),answer=str(payload.get("answer","")),expected=str(payload.get("expected","")),locally_correct=bool(payload.get("correct")),is_historical=True,
                created_at=_legacy_datetime(payload.get("created_at")) or datetime.now(timezone.utc))
            db.session.add(attempt)
            if not payload.get("correct"):
                db.session.add(MistakeRecord(user_id=g.user_id,source_id=key,subject=attempt.subject,topic=attempt.topic,prompt=attempt.prompt,answer=attempt.answer))
        elif kind=="exams":
            result=ExamResult(user_id=g.user_id,external_id=key,score=float(payload.get("grade",0)),total_questions=int(payload.get("total",0)),
                correct_answers=int(payload.get("correct",0)),details=payload.get("results",[]),is_historical=True,
                completed_at=_legacy_datetime(payload.get("finished_at")) or datetime.now(timezone.utc))
            db.session.add(result)
            for index,detail in enumerate(payload.get("results",[]) if isinstance(payload.get("results"),list) else []):
                if not isinstance(detail,dict):continue
                question_id=detail.get("question_id")
                if not isinstance(question_id,str) or not db.session.get(Question,question_id):question_id=None
                db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=f"{key}:exam:{index}",question_id=question_id,
                    subject=str(payload.get("subject",""))[:200],topic=str(detail.get("topic", ""))[:200],
                    prompt=str(detail.get("prompt",""))[:10000],answer=str(detail.get("answer",""))[:10000],
                    expected=str(detail.get("expected",detail.get("expected_answer","")))[:10000],
                    locally_correct=bool(detail.get("correct",detail.get("is_correct",False))),is_historical=True,
                    created_at=_legacy_datetime(detail.get("created_at") or payload.get("finished_at")) or datetime.now(timezone.utc)))
        elif kind=="notes":
            client_id=str(payload.get("id",key))
            existing=Note.query.filter_by(user_id=g.user_id,client_id=client_id).first()
            if existing is None:
                db.session.add(Note(user_id=g.user_id,client_id=client_id,title=str(payload.get("title","Заметка"))[:200],content=str(payload.get("body","")),created_at=_legacy_datetime(payload.get("created_at")) or datetime.now(timezone.utc),updated_at=_legacy_datetime(payload.get("updated_at")) or datetime.now(timezone.utc)))
        elif kind=="settings":
            setting=UserSetting.query.get(g.user_id) or UserSetting(user_id=g.user_id)
            legacy_key=str(payload.get("key","legacy"));legacy_value=payload.get("value")
            setting.preferences={**(setting.preferences or {}),legacy_key:legacy_value}
            db.session.add(setting)
            decoded=legacy_value
            if isinstance(decoded,str):
                try:decoded=json.loads(decoded)
                except (TypeError,ValueError):decoded=None
            if legacy_key=="online:pet_name" and isinstance(decoded,str):
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.display_name=decoded[:80];db.session.add(pet_row)
            elif legacy_key=="online:pet_state" and isinstance(decoded,dict):
                pet_row=UserPet.query.get(g.user_id) or UserPet(user_id=g.user_id)
                pet_row.state=decoded;db.session.add(pet_row)
            elif legacy_key.startswith("online:achievement:") and isinstance(decoded,dict):
                achievement_id=legacy_key.removeprefix("online:achievement:")
                if db.session.get(Achievement,achievement_id) and not UserAchievement.query.filter_by(user_id=g.user_id,achievement_id=achievement_id).first():
                    db.session.add(UserAchievement(user_id=g.user_id,achievement_id=achievement_id,
                        earned_at=_legacy_datetime(decoded.get("earned_at")) or datetime.now(timezone.utc)))
            if legacy_key=="assessment_history_v1" and isinstance(decoded,list):
                for session_index,session in enumerate(decoded):
                    if not isinstance(session,dict):continue
                    if session.get("mode")=="exam":continue
                    session_id=str(session.get("session_id",session_index))[:80]
                    session_start=_legacy_datetime(session.get("created_at"))
                    session_end=_legacy_datetime(session.get("finished_at"))
                    items=session.get("items",[])
                    if not isinstance(items,list):continue
                    for index,detail in enumerate(items):
                        if not isinstance(detail,dict):continue
                        source_id=f"{key}:assessment:{session_id}:{index}"[:160]
                        if HistoricalAttempt.query.filter_by(user_id=g.user_id,source_id=source_id).first():continue
                        subject_name=str(detail.get("subject",session.get("subject","")))[:200]
                        topic_name=str(detail.get("topic",session.get("topic","")))[:200]
                        prompt_text=str(detail.get("prompt",detail.get("question","")))[:10000]
                        answer_text=str(detail.get("answer",""))[:10000]
                        locally_correct=bool(detail.get("correct",False))
                        detail_time=_legacy_datetime(detail.get("created_at") or session.get("finished_at") or session.get("created_at")) or datetime.now(timezone.utc)
                        if session_start and session_end:
                            duplicate=HistoricalAttempt.query.filter_by(user_id=g.user_id,subject=subject_name,topic=topic_name,
                                prompt=prompt_text,answer=answer_text,locally_correct=locally_correct,is_historical=True).filter(
                                    HistoricalAttempt.created_at>=session_start,HistoricalAttempt.created_at<=session_end).first()
                            if duplicate:
                                question_id=detail.get("question_id")
                                if isinstance(question_id,str) and db.session.get(Question,question_id) and duplicate.question_id is None:duplicate.question_id=question_id
                                continue
                        question_id=detail.get("question_id")
                        if not isinstance(question_id,str) or not db.session.get(Question,question_id):question_id=None
                        db.session.add(HistoricalAttempt(user_id=g.user_id,source_id=source_id,question_id=question_id,
                            subject=subject_name,topic=topic_name,prompt=prompt_text,answer=answer_text,
                            expected=str(detail.get("expected",detail.get("expected_answer","")))[:10000],
                            locally_correct=locally_correct,is_historical=True,created_at=detail_time))
            elif legacy_key=="assessment_mistakes_v1" and isinstance(decoded,list):
                for index,entry in enumerate(decoded):
                    if not isinstance(entry,dict):continue
                    source_id="legacy-mistake:"+str(entry.get("mistake_id",f"{key}:{index}"))[:130]
                    mistake=MistakeRecord.query.filter_by(user_id=g.user_id,source_id=source_id).first()
                    if mistake is None:mistake=MistakeRecord(user_id=g.user_id,source_id=source_id,is_historical=True)
                    question=entry.get("question") if isinstance(entry.get("question"),dict) else {}
                    state=str(entry.get("status","open"))
                    mistake.subject=str(entry.get("subject",""))[:200];mistake.topic=str(entry.get("topic",""))[:200]
                    mistake.prompt=str(question.get("prompt",entry.get("prompt","")))[:10000]
                    mistake.answer=str(entry.get("last_answer",""))[:10000]
                    mistake.resolved=state=="resolved";mistake.status=state if state in {"open","later","resolved"} else "open"
                    try:mistake.times_missed=max(1,int(entry.get("times_missed",1)))
                    except (TypeError,ValueError):mistake.times_missed=1
                    mistake.last_review_answer=str(entry.get("last_review_answer",""))[:10000]
                    mistake.created_at=_legacy_datetime(entry.get("created_at")) or datetime.now(timezone.utc)
                    db.session.add(mistake)
        payload={k:v for k,v in payload.items() if k not in {"xp","xp_awarded"}}
        payload["verification"]="legacy_unverified"
        activity=UserActivity(user_id=g.user_id,event_key=key,event_type="legacy_"+kind[:60],payload=payload)
        activity.occurred_at=_legacy_datetime(payload.get("created_at") or payload.get("finished_at") or payload.get("updated_at")) or datetime.now(timezone.utc)
        db.session.add(activity)
        imported+=1
    if data.get("is_last"):
        db.session.add(HistoricalImport(user_id=g.user_id,source_hash=source_hash,record_count=imported))
    db.session.commit()
    return jsonify(imported=imported,duplicates=len(records)-imported),201

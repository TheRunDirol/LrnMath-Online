"""Account-authenticated offline snapshot for the Desktop learning client."""
from flask import current_app, jsonify, make_response, request
from sqlalchemy.orm import load_only

from .extensions import db, limiter
from .models import (ExamDefinition, ExamQuestion, Question, QuestionAnswerKey,
                     QuestionOption, Subject, Topic, MemoryCard)
from .routes import api, require_user
from .exam_admin import exam_public_version
from .question_storage import question_image_download_url
from .models import Lesson
from core.youtube import youtube_video_id


@api.get("/desktop/catalog")
@require_user
@limiter.limit("20 per minute")
def desktop_catalog():
    # Questions assigned to an exam are fetched through the protected exam-start
    # endpoint. Never put their answer keys in an offline client snapshot.
    page=request.args.get("page", 1, type=int)
    per_page=request.args.get("per_page", 100, type=int)
    if page is None or page < 1 or per_page is None or not 1 <= per_page <= 200:
        return jsonify(error="Некорректная страница каталога"), 400
    exam_question_ids=db.session.query(ExamQuestion.question_id)
    query=(db.session.query(Question, Topic, Subject, QuestionAnswerKey)
          .join(Topic, Question.topic_id==Topic.id)
          .join(Subject, Topic.subject_id==Subject.id)
          .join(QuestionAnswerKey, QuestionAnswerKey.question_id==Question.id)
          .options(load_only(Question.id,Question.topic_id,Question.question_text,
                             Question.question_type,Question.difficulty,Question.explanation,
                             Question.points,Question.is_active,Question.hint,Question.image_url,
                             Question.formulas,Question.translations))
          .filter(Question.is_active.is_(True),Topic.is_active.is_(True),
                  Subject.is_active.is_(True),~Question.id.in_(exam_question_ids)))
    total=query.count()
    pages=max(1,(total+per_page-1)//per_page)
    if page>pages:
        return jsonify(error="Страница каталога не существует"), 400
    rows=query.order_by(Question.id).offset((page-1)*per_page).limit(per_page).all()
    options={}
    if rows:
        for row in (QuestionOption.query.filter(QuestionOption.question_id.in_([q.id for q,_,_,_ in rows]))
                    .order_by(QuestionOption.question_id,QuestionOption.position)):
            options.setdefault(row.question_id,[]).append({"id":row.id,"text":row.option_text})
    exams=[]
    videos=[]
    if page==1:
        for exam in ExamDefinition.query.filter_by(archived=False).order_by(ExamDefinition.id).all():
            ids=[link.question_id for link in ExamQuestion.query.filter_by(exam_id=exam.id).order_by(ExamQuestion.position)]
            exams.append(dict(id=exam.id,title=exam.title,description=exam.description,
                translations=exam.translations or {},
                subject_id=exam.subject_id,topic_ids=exam.topic_ids,question_ids=ids,
                question_count=exam.question_count,duration_minutes=exam.duration_minutes,
                pass_points=exam.pass_points,max_points=exam.max_points,shuffle=exam.shuffle,
                version=exam_public_version(exam,ids)))
        lesson_rows=(db.session.query(Lesson,Topic,Subject).join(Topic,Lesson.topic_id==Topic.id)
                     .join(Subject,Topic.subject_id==Subject.id)
                     .filter(Lesson.is_published.is_(True),Topic.is_active.is_(True),Subject.is_active.is_(True)).all())
        for lesson,topic,subject in lesson_rows:
            blocks=lesson.content.get("blocks",[]) if isinstance(lesson.content,dict) else []
            for position,block in enumerate(blocks if isinstance(blocks,list) else []):
                if not isinstance(block,dict) or block.get("type")!="video" or not youtube_video_id(block.get("url")):continue
                videos.append(dict(id=f"{lesson.id}:{position}",subject_id=subject.id,topic_id=topic.id,
                    title=str(block.get("title") or "Видеоурок")[:200],url=block["url"],
                    language=block.get("language") if block.get("language") in {"ru","kk","en"} else "ru",
                    position=block.get("position",position) if type(block.get("position",position)) is int else position))
    # Materialize all catalog rows first; signing private image URLs performs
    # outbound Storage requests and must not hold the ORM connection open.
    questions=[dict(id=q.id,subject_id=s.id,subject=s.name,subject_translations=s.translations or {},
        topic_id=t.id,topic=t.name,topic_translations=t.translations or {},
        prompt=q.question_text,answer_type=q.question_type,answer_key=key.answer,
        validator=key.validator,explanation=q.explanation,difficulty=q.difficulty,
        hint=q.hint,image_url=q.image_url,
        translations=q.translations or {},
        image_download_url=None,formulas=q.formulas or [],
        options=options.get(q.id,[]),points=q.points)
        for q,t,s,key in rows]
    if any(question["image_url"] for question in questions):
        db.session.remove()
    for question in questions:
        question["image_download_url"]=question_image_download_url(question["image_url"])
    current_app.logger.info("desktop_catalog_page page=%s pages=%s total=%s returned=%s",page,pages,total,len(questions))
    response=make_response(jsonify(questions=questions,exams=exams,videos=videos,page=page,pages=pages,total=total))
    response.headers["Cache-Control"]="private, no-store"
    return response


@api.get("/desktop/flashcards")
@require_user
@limiter.limit("20 per minute")
def desktop_flashcards():
    page=request.args.get("page",1,type=int);per_page=request.args.get("per_page",100,type=int)
    if page is None or page<1 or per_page is None or not 1<=per_page<=200:
        return jsonify(error="Некорректная страница каталога карточек"),400
    query=(db.session.query(MemoryCard,Topic,Subject)
        .join(Topic,MemoryCard.topic_id==Topic.id).join(Subject,Topic.subject_id==Subject.id)
        .filter(MemoryCard.is_published.is_(True),MemoryCard.is_archived.is_(False),Topic.is_active.is_(True),Subject.is_active.is_(True)))
    total=query.count();pages=max(1,(total+per_page-1)//per_page)
    if page>pages:return jsonify(error="Страница каталога карточек не существует"),400
    rows=query.order_by(MemoryCard.id).offset((page-1)*per_page).limit(per_page).all()
    items=[dict(id=card.id,subject_id=subject.id,subject=subject.name,subject_translations=subject.translations or {},
        topic_id=topic.id,topic=topic.name,topic_translations=topic.translations or {},
        front=card.front,back=card.back,description=card.description,image_url=card.image_url,
        translations=card.translations or {},
        formulas=card.formulas or [],
        version=card.version,updated_at=card.updated_at.isoformat() if card.updated_at else None)
        for card,topic,subject in rows]
    if any(item["image_url"] for item in items):
        db.session.remove()
    for item in items:
        item["image_download_url"]=question_image_download_url(item["image_url"])
    response=make_response(jsonify(items=items,page=page,pages=pages,total=total))
    response.headers["Cache-Control"]="private, no-store"
    return response

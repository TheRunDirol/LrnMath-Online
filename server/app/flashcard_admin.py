"""Separated CMS and account progress API for memory cards."""
import re
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import urlsplit

from flask import current_app,g, jsonify, request
from core.content_language import validate_translations
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .extensions import db, limiter
from .models import (AuditLog, MemoryCard, Topic, UserMemoryCardReview)
from .question_admin import local_catalog, topic_subject, ensure_topic
from .question_storage import question_image_download_url
from .routes import api, require_admin, require_user

_ID = re.compile(r"[A-Za-z0-9_.-]{1,160}")


def _utc_datetime(value, *, default=None, assume_naive_utc=False):
    if value is None:
        return default
    if isinstance(value, datetime):
        parsed=value
    else:
        if not isinstance(value, str) or len(value) > 64:
            raise ValueError("Некорректное время повторения")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("Некорректное время повторения") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        if not assume_naive_utc:
            raise ValueError("Время повторения должно содержать часовой пояс")
        parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _utc_iso(value):
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _clean_text(value, name, limit, required=False):
    if (not isinstance(value, str) or len(value) > limit or "\x00" in value
            or (required and not value.strip())):
        raise ValueError(f"Поле «{name}» обязательно и должно быть не длиннее {limit} символов")
    return value.strip()


def _payload(data, old=None):
    if not isinstance(data, dict):
        raise ValueError("Ожидался объект карточки")
    allowed={"id","subject_id","topic_id","front","back","description","image_url","formulas","is_published","is_archived","translations"}
    if set(data)-allowed:raise ValueError("Карточка содержит неизвестные поля")
    item={"id":uuid4().hex,"front":"","back":"","description":"","image_url":None,"formulas":[],"is_published":False,"is_archived":False,"translations":{},**(old or {}),**data}
    if not isinstance(item["id"],str) or not _ID.fullmatch(item["id"]):raise ValueError("Некорректный ID карточки")
    topic_id=item.get("topic_id")
    if not isinstance(topic_id,str) or topic_id not in local_catalog():raise ValueError("Выберите тему из каталога")
    subject_id=topic_subject(topic_id)
    if data.get("subject_id",subject_id)!=subject_id:raise ValueError("Тема не принадлежит выбранному предмету")
    item["subject_id"]=subject_id
    for field,limit,required in (("front",12000,True),("back",20000,True),("description",8000,False)):
        item[field]=_clean_text(item.get(field,""),field,limit,required)
    image=item.get("image_url")
    if image is not None:
        image=_clean_text(image,"image_url",2048)
        if image:
            base=current_app.config.get("SUPABASE_URL","").rstrip("/");bucket=current_app.config.get("SUPABASE_QUESTION_BUCKET","").strip()
            parsed=urlsplit(image);prefix=f"/storage/v1/object/public/{bucket}/"
            if not base or parsed.scheme!="https" or parsed.netloc!=urlsplit(base).netloc or not bucket or not parsed.path.startswith(prefix):
                raise ValueError("Иллюстрация должна быть загружена в защищённое хранилище LrnMath")
        item["image_url"]=image or None
    formulas=item.get("formulas",[])
    if not isinstance(formulas,list) or len(formulas)>30 or any(not isinstance(x,str) or len(x)>4000 for x in formulas):
        raise ValueError("Укажите не более 30 формул LaTeX длиной до 4000 символов")
    item["formulas"]=[x.strip() for x in formulas if x.strip()]
    item["translations"]=validate_translations(item.get("translations") or {},
        {"title":240,"front":12000,"back":20000,"description":8000,"notes":8000})
    for field in ("is_published","is_archived"):
        if type(item[field]) is not bool:raise ValueError("Некорректный статус карточки")
    if item["is_archived"]:item["is_published"]=False
    return item


def _serialize(card):
    topic=db.session.get(Topic,card.topic_id)
    return {"id":card.id,"topic_id":card.topic_id,"subject_id":topic.subject_id,
            "front":card.front,"back":card.back,"description":card.description,"translations":card.translations or {},
            "image_url":card.image_url,"formulas":card.formulas or [],
            "is_published":card.is_published,"is_archived":card.is_archived,
            "version":card.version,"updated_at":card.updated_at.isoformat() if card.updated_at else None}


def _add_image_preview(item):
    # Serialize all ORM-backed data before releasing the session for Storage I/O.
    db.session.remove()
    item["image_preview_url"]=question_image_download_url(item.get("image_url"))
    return item


@api.get("/admin/flashcards")
@require_admin
@limiter.limit("60 per minute")
def list_flashcards():
    query=MemoryCard.query.join(Topic,MemoryCard.topic_id==Topic.id)
    search=request.args.get("search","").strip()[:160]
    if search:query=query.filter(or_(MemoryCard.front.icontains(search,autoescape=True),MemoryCard.back.icontains(search,autoescape=True),MemoryCard.id.icontains(search,autoescape=True)))
    for key,column in (("topic_id",MemoryCard.topic_id),("subject_id",Topic.subject_id)):
        if request.args.get(key):query=query.filter(column==request.args[key])
    if request.args.get("status")=="published":query=query.filter_by(is_published=True,is_archived=False)
    elif request.args.get("status")=="draft":query=query.filter_by(is_published=False,is_archived=False)
    elif request.args.get("status")=="archived":query=query.filter_by(is_archived=True)
    query=query.order_by(MemoryCard.updated_at.desc(),MemoryCard.id)
    total=query.order_by(None).count();size=30;pages=max(1,(total+size-1)//size);page=max(1,min(pages,request.args.get("page",1,type=int)))
    cards=query.offset((page-1)*size).limit(size).all()
    items=[_serialize(card) for card in cards]
    db.session.remove()
    for item in items:item["image_preview_url"]=question_image_download_url(item.get("image_url"))
    return jsonify(items=items,page=page,pages=pages,total=total)


@api.get("/admin/flashcards/<card_id>")
@require_admin
def get_flashcard(card_id):
    card=db.session.get(MemoryCard,card_id)
    if not card:return jsonify(error="Карточка не найдена"),404
    item=_serialize(card)
    return jsonify(item=_add_image_preview(item)),200


@api.post("/admin/flashcards")
@require_admin
def create_flashcard():
    try:item=_payload(request.get_json(silent=True))
    except ValueError as error:return jsonify(error=str(error)),400
    if db.session.get(MemoryCard,item["id"]):return jsonify(error="ID карточки уже существует"),409
    ensure_topic(item["topic_id"])
    card=MemoryCard(id=item["id"],topic_id=item["topic_id"],front=item["front"],back=item["back"],description=item["description"],translations=item["translations"],image_url=item["image_url"],formulas=item["formulas"],is_published=item["is_published"],is_archived=item["is_archived"],created_by=g.user_id)
    db.session.add(card);db.session.add(AuditLog(actor_id=g.user_id,action="create_memory_card",target_type="memory_card",target_id=card.id))
    db.session.commit();item=_serialize(card)
    return jsonify(item=_add_image_preview(item)),201


@api.patch("/admin/flashcards/<card_id>")
@require_admin
def update_flashcard(card_id):
    card=db.session.get(MemoryCard,card_id)
    if not card:return jsonify(error="Карточка не найдена"),404
    try:item=_payload(request.get_json(silent=True),_serialize(card))
    except ValueError as error:return jsonify(error=str(error)),400
    ensure_topic(item["topic_id"])
    for name in ("topic_id","front","back","description","translations","image_url","formulas","is_published","is_archived"):setattr(card,name,item[name])
    card.version+=1;card.updated_at=datetime.now(timezone.utc)
    db.session.add(AuditLog(actor_id=g.user_id,action="update_memory_card",target_type="memory_card",target_id=card.id))
    db.session.commit();item=_serialize(card)
    return jsonify(item=_add_image_preview(item))


@api.delete("/admin/flashcards/<card_id>")
@require_admin
def delete_flashcard(card_id):
    card=db.session.get(MemoryCard,card_id)
    if not card:return "",204
    if UserMemoryCardReview.query.filter_by(card_id=card.id).first():
        return jsonify(error="У карточки есть история изучения. Архивируйте её, чтобы сохранить историю."),409
    db.session.add(AuditLog(actor_id=g.user_id,action="delete_memory_card",target_type="memory_card",target_id=card.id))
    db.session.delete(card);db.session.commit();return "",204


@api.get("/flashcards/progress")
@require_user
def flashcard_progress():
    rows=(db.session.query(UserMemoryCardReview.card_id,UserMemoryCardReview.result,
                           UserMemoryCardReview.reviewed_at,UserMemoryCardReview.received_at)
          .filter_by(user_id=g.user_id).order_by(UserMemoryCardReview.reviewed_at.desc(),
                                                UserMemoryCardReview.event_id.desc()).all())
    latest={};events=[]
    for card_id,result,reviewed_at,received_at in rows:
        if card_id not in latest:
            latest[card_id]={"result":result,"reviewed_at":_utc_iso(reviewed_at),
                             "received_at":_utc_iso(received_at)}
    all_rows=UserMemoryCardReview.query.filter_by(user_id=g.user_id).order_by(
        UserMemoryCardReview.reviewed_at.desc(),UserMemoryCardReview.event_id.desc()).limit(10000)
    for row in all_rows:
        events.append({"event_id":row.event_id,"card_id":row.card_id,"result":row.result,
                       "reviewed_at":_utc_iso(row.reviewed_at),"received_at":_utc_iso(row.received_at)})
    return jsonify(items=latest,events=events)


@api.post("/flashcards/progress")
@require_user
@limiter.limit("120 per minute")
def save_flashcard_progress():
    data=request.get_json(silent=True) or {};events=data.get("events")
    if not isinstance(events,list) or len(events)>100:return jsonify(error="Некорректный список повторений"),400
    now=datetime.now(timezone.utc)
    normalized={};rejected=[];conflicted_ids=set()
    for event in events:
        if not isinstance(event,dict):return jsonify(error="Некорректное событие повторения"),400
        event_id=event.get("event_id");card_id=event.get("card_id");result=event.get("result")
        if not isinstance(event_id,str) or not _ID.fullmatch(event_id) or not isinstance(card_id,str) or not _ID.fullmatch(card_id) or result not in {"known","repeat"}:
            return jsonify(error="Некорректное событие повторения"),400
        try:
            supplied_time=event.get("reviewed_at")
            reviewed_at=_utc_datetime(supplied_time,default=now)
        except ValueError:
            normalized.pop(event_id,None);conflicted_ids.add(event_id)
            rejected.append({"event_id":event_id,"reason":"invalid_reviewed_at"})
            continue
        item={"event_id":event_id,"card_id":card_id,"result":result,
              "reviewed_at":reviewed_at,"has_reviewed_at":supplied_time is not None}
        if event_id in conflicted_ids:
            continue
        previous=normalized.get(event_id)
        if previous and (previous["card_id"]!=card_id or previous["result"]!=result
                         or previous["reviewed_at"]!=reviewed_at):
            normalized.pop(event_id,None);conflicted_ids.add(event_id)
            rejected.append({"event_id":event_id,"reason":"duplicate_event_id_in_batch"})
            continue
        normalized[event_id]=item

    accepted_events={};inserted_count=0
    try:
        dialect=db.session.get_bind().dialect.name
        insert_event=postgres_insert if dialect=="postgresql" else sqlite_insert if dialect=="sqlite" else None
        if insert_event is None:
            return jsonify(error="Хранилище повторений не поддерживает атомарную идемпотентную вставку"),503

        for event_id,item in normalized.items():
            prior=db.session.get(UserMemoryCardReview,event_id)
            if prior is not None:
                same=(prior.user_id==g.user_id and prior.card_id==item["card_id"]
                      and prior.result==item["result"])
                prior_time=_utc_datetime(prior.reviewed_at,assume_naive_utc=True)
                if same and (not item["has_reviewed_at"] or prior_time==item["reviewed_at"]):
                    accepted_events[event_id]=prior
                else:
                    rejected.append({"event_id":event_id,"reason":"event_id_conflict"})
                continue

            card=db.session.get(MemoryCard,item["card_id"])
            if not card or (not card.is_published and not card.is_archived):
                rejected.append({"event_id":event_id,"reason":"card_unavailable"})
                continue
            received_at=datetime.now(timezone.utc)
            statement=insert_event(UserMemoryCardReview).values(
                event_id=event_id,
                user_id=g.user_id,
                card_id=item["card_id"],
                result=item["result"],
                reviewed_at=item["reviewed_at"],
                received_at=received_at,
            ).on_conflict_do_nothing(index_elements=["event_id"])
            outcome=db.session.execute(statement)
            inserted_count+=max(0,int(outcome.rowcount or 0))

            # Re-read after the atomic insert. On a concurrent duplicate this
            # yields the winner's row and applies the same ownership/content test.
            stored=db.session.get(UserMemoryCardReview,event_id)
            same=(stored is not None and stored.user_id==g.user_id
                  and stored.card_id==item["card_id"] and stored.result==item["result"])
            stored_time=_utc_datetime(stored.reviewed_at,assume_naive_utc=True) if stored is not None else None
            if same and stored_time==item["reviewed_at"]:
                accepted_events[event_id]=stored
            else:
                rejected.append({"event_id":event_id,"reason":"event_id_conflict"})

        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Не удалось сохранить повторения карточек; события можно отправить повторно",
                       code="review_storage_unavailable"),503

    confirmed=[{"event_id":event.event_id,"card_id":event.card_id,"result":event.result,
                "reviewed_at":_utc_iso(event.reviewed_at),"received_at":_utc_iso(event.received_at)}
               for event in accepted_events.values()]
    payload={"accepted":inserted_count,"accepted_event_ids":list(accepted_events),
             "confirmed_events":confirmed,"rejected_events":rejected}
    if rejected:
        payload.update(error="Часть повторений не принята; подтверждённые события перечислены отдельно",
                       code="partial_review_batch")
        return jsonify(payload),409
    return jsonify(payload)

"""Private support inbox. Attachments are served only to authenticated admins."""
from datetime import datetime, timezone
from html import escape
from io import BytesIO
import re
from uuid import uuid4

from flask import current_app, jsonify, request, send_file
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db, limiter
from .mailer import MailDeliveryError, send_notification_email
from .models import SupportAttachment, SupportTicket
from .routes import api, require_admin

CATEGORIES = {"desktop", "website", "account", "content", "other"}
EMAIL = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


@api.post("/support/tickets")
@limiter.limit("5 per hour")
def create_support_ticket():
    email = request.form.get("email", "").strip()
    category = request.form.get("category", "")
    message = request.form.get("message", "").strip()
    if len(email) > 320 or not EMAIL.fullmatch(email) or category not in CATEGORIES or not 10 <= len(message) <= 5000:
        return jsonify(error="Проверьте email, тему и сообщение (10–5000 символов)."), 400
    files = request.files.getlist("images")
    if len(files) > 3:
        return jsonify(error="Можно прикрепить до трёх изображений."), 400
    attachments = []
    for file in files:
        raw = file.read(1024 * 1024 + 1)
        if not raw or len(raw) > 1024 * 1024:
            return jsonify(error="Размер каждого изображения должен быть до 1 МБ."), 400
        try:
            with Image.open(BytesIO(raw)) as image:
                if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 12_000_000:
                    raise ValueError()
                image.load()
                output = BytesIO()
                image.convert("RGB").save(output, format="JPEG", quality=85)
                if output.tell() > 2 * 1024 * 1024:
                    raise ValueError()
                attachments.append(output.getvalue())
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
            return jsonify(error="Допустимы корректные PNG, JPEG и WebP."), 400
    ticket = SupportTicket(id=str(uuid4()), email=email, category=category, message=message, status="open")
    try:
        db.session.add(ticket)
        # Insert the parent first even when the ORM models have no relationship.
        db.session.flush()
        for content in attachments:
            db.session.add(SupportAttachment(id=str(uuid4()), ticket_id=ticket.id, content_type="image/jpeg", content=content))
        db.session.commit()
    except SQLAlchemyError as error:
        db.session.rollback()
        original = getattr(error, "orig", None)
        state = getattr(original, "sqlstate", None)
        current_app.logger.warning("Support ticket storage failed type=%s sqlstate=%s", type(error).__name__, state)
        reason = ("schema_missing" if state == "42P01" else
                  "permission_denied" if state == "42501" else
                  "connection_unavailable" if type(error).__name__ in {"OperationalError", "TimeoutError"} else
                  "database_error")
        return jsonify(error="Служба поддержки временно недоступна. Попробуйте позже.",
                       code="support_storage_unavailable", reason=reason), 503
    return jsonify(id=ticket.id), 201


@api.get("/admin/support/tickets")
@require_admin
def list_support_tickets():
    page = max(1, request.args.get("page", 1, type=int))
    rows = SupportTicket.query.order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc()).paginate(page=page, per_page=20, error_out=False)
    return jsonify(items=[{"id": t.id, "email": t.email, "category": t.category, "status": t.status,
                           "created_at": t.created_at.isoformat()} for t in rows.items], pages=rows.pages)


@api.get("/admin/support/tickets/<ticket_id>")
@require_admin
def support_ticket_detail(ticket_id):
    ticket = db.session.get(SupportTicket, ticket_id)
    if not ticket:
        return jsonify(error="Заявка не найдена."), 404
    ids = db.session.scalars(db.select(SupportAttachment.id).where(SupportAttachment.ticket_id == ticket.id)).all()
    return jsonify(id=ticket.id, email=ticket.email, category=ticket.category, message=ticket.message,
                   status=ticket.status, reply=ticket.reply, attachments=ids)


@api.get("/admin/support/attachments/<attachment_id>")
@require_admin
def support_attachment(attachment_id):
    attachment = db.session.get(SupportAttachment, attachment_id)
    if not attachment:
        return jsonify(error="Вложение не найдено."), 404
    response = send_file(BytesIO(attachment.content), mimetype=attachment.content_type)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@api.post("/admin/support/tickets/<ticket_id>/reply")
@require_admin
@limiter.limit("30 per hour")
def reply_support_ticket(ticket_id):
    body = request.get_json(silent=True)
    reply = body.get("reply", "").strip() if isinstance(body, dict) and isinstance(body.get("reply"), str) else ""
    if not 1 <= len(reply) <= 5000:
        return jsonify(error="Введите ответ до 5000 символов."), 400
    if not current_app.config.get("RESEND_API_KEY") or not current_app.config.get("RESEND_FROM_EMAIL"):
        return jsonify(error="Почтовая отправка Resend не настроена."), 503
    ticket = db.session.get(SupportTicket, ticket_id)
    if not ticket:
        return jsonify(error="Заявка не найдена."), 404
    if ticket.status != "open":
        return jsonify(error="Ответ уже отправлен или отправка проверяется."), 409
    # Claim before sending to avoid simultaneous duplicate emails. An interrupted
    # delivery remains in sending state for manual reconciliation.
    recipient = ticket.email
    changed = SupportTicket.query.filter_by(id=ticket_id, status="open").update(
        {"status": "sending", "reply": reply}, synchronize_session=False)
    db.session.commit()
    if not changed:
        return jsonify(error="Заявка уже обрабатывается."), 409
    db.session.remove()
    try:
        send_notification_email(recipient, "Ответ поддержки LrnMath", "<p>" + escape(reply).replace("\n", "<br>") + "</p>", reply)
    except MailDeliveryError as error:
        # Delivery may have reached the provider. Keep the claim for review.
        return jsonify(error=str(error) + ". Проверьте доставку перед повторной отправкой."), 503
    ticket = db.session.get(SupportTicket, ticket_id)
    ticket.status = "replied"
    ticket.replied_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(ok=True)

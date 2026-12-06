"""Server-side transactional email helper for non-auth notifications.

Supabase Auth confirmation and password-recovery messages should use Supabase
Custom SMTP. This helper is reserved for application notifications and never
accepts or stores user passwords.
"""
import logging
import re

from flask import current_app

logger = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$")


class MailDeliveryError(RuntimeError):
    """A safe-to-display email delivery error without provider credentials."""


def send_notification_email(to, subject, html, text=None):
    """Send a system notification through Resend; never called by Auth flows."""
    recipient = str(to or "").strip()
    subject = str(subject or "").strip()
    html = str(html or "")
    if not _EMAIL_RE.fullmatch(recipient):
        raise ValueError("Укажите корректный адрес получателя")
    if not subject or len(subject) > 180 or not html:
        raise ValueError("Для письма нужны тема и HTML-содержимое")

    api_key = current_app.config.get("RESEND_API_KEY")
    sender_email = current_app.config.get("RESEND_FROM_EMAIL")
    sender_name = current_app.config.get("RESEND_FROM_NAME") or "LrnMath"
    if not api_key or not sender_email:
        raise MailDeliveryError("Отправка системных писем не настроена")
    if not _EMAIL_RE.fullmatch(sender_email):
        raise MailDeliveryError("Адрес отправителя Resend настроен некорректно")

    try:
        import resend
        resend.api_key = api_key
        message = {"from": f"{sender_name} <{sender_email}>",
                   "to": [recipient], "subject": subject, "html": html}
        if text:
            message["text"] = str(text)
        result = resend.Emails.send(message)
        if isinstance(result, dict):
            message_id = result.get("id")
        else:
            message_id = getattr(result, "id", None)
        return {"id": message_id}
    except Exception as error:
        # Provider exceptions are intentionally not logged verbatim: they may
        # contain request details. The API key itself is never included.
        logger.warning("Resend delivery failed (%s)", type(error).__name__)
        raise MailDeliveryError("Не удалось отправить системное письмо через Resend") from None

"""Server-mediated storage for question illustrations.

The bucket is public-read because published questions are public learning
content. Only Flask can upload objects; the Supabase secret key never leaves
the backend. Create the bucket in Supabase with public reads and no anonymous
write policy before enabling uploads.
"""
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import quote
import re
from uuid import uuid4
from urllib.request import Request, urlopen

from flask import current_app, g
from PIL import Image, ImageOps, UnidentifiedImageError


class QuestionStorageError(Exception):
    pass


def _bucket():
    name = current_app.config.get("SUPABASE_QUESTION_BUCKET", "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,62}", name):
        raise QuestionStorageError("Настройте SUPABASE_QUESTION_BUCKET в конфигурации сервера")
    return name


def _jpeg(raw):
    if not raw or len(raw) > 4 * 1024 * 1024:
        raise ValueError("Изображение должно быть не больше 4 МБ")
    try:
        Image.MAX_IMAGE_PIXELS = 24_000_000
        with Image.open(BytesIO(raw)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Поддерживаются JPEG, PNG и WebP")
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, "JPEG", quality=88, optimize=True)
            value = output.getvalue()
            if len(value) > 4 * 1024 * 1024:
                raise ValueError("После обработки изображение всё ещё больше 4 МБ")
            return value
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось обработать изображение") from error


def upload_question_image(raw):
    base = current_app.config.get("SUPABASE_URL", "").rstrip("/")
    key = current_app.config.get("SUPABASE_SECRET_KEY", "")
    if not base or not key:
        raise QuestionStorageError("Серверное хранилище изображений не настроено")
    bucket = _bucket()
    image = _jpeg(raw)
    path = f"{g.user_id}/{uuid4().hex}.jpg"
    endpoint = f"{base}/storage/v1/object/{bucket}/{quote(path, safe='/')}"
    req = Request(endpoint, data=image, headers={
        "apikey": key,
        "Content-Type": "image/jpeg", "x-upsert": "false",
    }, method="POST")
    try:
        with urlopen(req, timeout=20):
            pass
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        current_app.logger.warning("Question image upload failed (exception=%s, status=%s)",
                                   type(error).__name__, getattr(error, "code", None))
        raise QuestionStorageError("Supabase Storage не принял изображение") from error
    return f"{base}/storage/v1/object/public/{bucket}/{quote(path, safe='/')}"

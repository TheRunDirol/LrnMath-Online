"""Server-mediated storage and temporary read access for question images."""
from io import BytesIO
import json
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit, unquote
import re
import time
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


def _storage_headers(key, content_type):
    """New secret keys use apikey; legacy service-role JWTs also need Bearer."""
    headers={"apikey":key,"Content-Type":content_type}
    if re.fullmatch(r"eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",key):
        headers["Authorization"]="Bearer "+key
    return headers


def question_image_download_url(image_url):
    """Return a public URL or a short-lived signed URL for our private bucket."""
    if not image_url:
        return None
    base = current_app.config.get("SUPABASE_URL", "").rstrip("/")
    bucket = current_app.config.get("SUPABASE_QUESTION_BUCKET", "").strip()
    parsed = urlsplit(image_url)
    prefix = f"/storage/v1/object/public/{bucket}/"
    if not base or not bucket or parsed.scheme != "https" or parsed.netloc != urlsplit(base).netloc or not parsed.path.startswith(prefix):
        return image_url
    if current_app.config.get("SUPABASE_QUESTION_BUCKET_PUBLIC", False):
        return image_url
    cache=current_app.extensions.setdefault("question_image_signed_urls", {})
    cached=cache.get(image_url)
    if cached and cached[0]>time.monotonic():
        return cached[1]
    key = current_app.config.get("SUPABASE_SECRET_KEY", "")
    if not key:
        current_app.logger.warning("question_image_sign_failed reason=missing_server_key")
        return None
    path = parsed.path[len(prefix):]
    if not path or ".." in unquote(path).split("/"):
        return None
    endpoint = f"{base}/storage/v1/object/sign/{quote(bucket)}/{path}"
    request = Request(endpoint, data=json.dumps({"expiresIn": 3600}).encode(),
                      headers=_storage_headers(key,"application/json"), method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            signed = json.load(response).get("signedURL")
        if not isinstance(signed, str):
            raise ValueError("invalid_signed_url")
        if signed.startswith("/object/sign/"):
            download=base+"/storage/v1"+signed
        elif signed.startswith("/storage/v1/object/sign/"):
            download=base+signed
        else:
            download=signed
        target=urlsplit(download)
        expected_path=f"/storage/v1/object/sign/{bucket}/{path}"
        if (target.scheme!="https" or target.netloc!=urlsplit(base).netloc
                or target.path!=expected_path or target.fragment
                or not parse_qs(target.query).get("token")):
            raise ValueError("invalid_signed_url")
        if len(cache)>=1024:cache.clear()
        cache[image_url]=(time.monotonic()+3300,download)
        return download
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        current_app.logger.warning("question_image_sign_failed reason=%s status=%s",
                                   type(error).__name__, getattr(error, "code", None))
        return None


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
    req = Request(endpoint, data=image,
                  headers={**_storage_headers(key,"image/jpeg"),"x-upsert":"false"}, method="POST")
    try:
        with urlopen(req, timeout=20):
            pass
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        current_app.logger.warning("Question image upload failed (exception=%s, status=%s)",
                                   type(error).__name__, getattr(error, "code", None))
        raise QuestionStorageError("Supabase Storage не принял изображение") from error
    return f"{base}/storage/v1/object/public/{bucket}/{quote(path, safe='/')}"

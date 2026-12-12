"""Private Supabase Storage access for authenticated profile avatars."""
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
import os
import re

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError


class AvatarStorageError(Exception):
    pass


def avatar_bucket():
    name = os.getenv("SUPABASE_AVATAR_BUCKET", "lrnmath-avatars").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,62}", name):
        raise AvatarStorageError("Хранилище аватаров настроено некорректно")
    return name


def storage_path(reference, user_id):
    prefix = f"storage:{avatar_bucket()}/{user_id}/"
    if not isinstance(reference, str) or not reference.startswith(prefix):
        return None
    path = reference.removeprefix(f"storage:{avatar_bucket()}/")
    return path if re.fullmatch(r"[0-9a-f-]{36}/[0-9a-f]{32}\.jpg", path) else None


def process_image(raw):
    if not raw or len(raw) > 4 * 1024 * 1024:
        raise ValueError("Фотография должна быть размером не более 4 МБ")
    try:
        Image.MAX_IMAGE_PIXELS = 16_000_000
        with Image.open(BytesIO(raw)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Используйте JPEG, PNG или WebP")
            image = ImageOps.exif_transpose(source)
            if image.width < 96 or image.height < 96:
                raise ValueError("Минимальный размер фотографии — 96×96 пикселей")
            image = ImageOps.fit(image.convert("RGB"), (320, 320), method=Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, format="JPEG", quality=86, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать изображение") from error


def storage_request(method, path, data=None):
    base = current_app.config.get("SUPABASE_URL", "").rstrip("/")
    key = current_app.config.get("SUPABASE_SECRET_KEY", "")
    if not base or not key:
        raise AvatarStorageError("Серверное хранилище фотографий пока не настроено")
    endpoint = f"{base}/storage/v1/object/{'authenticated/' if method == 'GET' else ''}{avatar_bucket()}/{quote(path, safe='/')}"
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    if data is not None:
        headers["Content-Type"] = "image/jpeg"
    request = Request(endpoint, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return response.read(2 * 1024 * 1024) if method == "GET" else b""
    except (HTTPError, URLError, TimeoutError) as error:
        current_app.logger.warning("Avatar Storage operation failed: method=%s status=%s", method, getattr(error, "code", None))
        raise AvatarStorageError("Хранилище фотографий временно недоступно") from error

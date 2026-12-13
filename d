warning: in the working copy of 'server/app/question_storage.py', LF will be replaced by CRLF the next time Git touches it
[1mdiff --git a/server/app/question_storage.py b/server/app/question_storage.py[m
[1mindex 8e977e5..6801b49 100644[m
[1m--- a/server/app/question_storage.py[m
[1m+++ b/server/app/question_storage.py[m
[36m@@ -1,14 +1,10 @@[m
[31m-"""Server-mediated storage for question illustrations.[m
[31m-[m
[31m-The bucket is public-read because published questions are public learning[m
[31m-content. Only Flask can upload objects; the Supabase secret key never leaves[m
[31m-the backend. Create the bucket in Supabase with public reads and no anonymous[m
[31m-write policy before enabling uploads.[m
[31m-"""[m
[32m+[m[32m"""Server-mediated storage and temporary read access for question images."""[m
 from io import BytesIO[m
[32m+[m[32mimport json[m
 from urllib.error import HTTPError, URLError[m
[31m-from urllib.parse import quote[m
[32m+[m[32mfrom urllib.parse import quote, urlsplit, unquote[m
 import re[m
[32m+[m[32mimport time[m
 from uuid import uuid4[m
 from urllib.request import Request, urlopen[m
 [m
[36m@@ -27,6 +23,55 @@[m [mdef _bucket():[m
     return name[m
 [m
 [m
[32m+[m[32mdef _storage_headers(key, content_type):[m
[32m+[m[32m    """New secret keys use apikey; legacy service-role JWTs also need Bearer."""[m
[32m+[m[32m    headers={"apikey":key,"Content-Type":content_type}[m
[32m+[m[32m    if re.fullmatch(r"eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",key):[m
[32m+[m[32m        headers["Authorization"]="Bearer "+key[m
[32m+[m[32m    return headers[m
[32m+[m
[32m+[m
[32m+[m[32mdef question_image_download_url(image_url):[m
[32m+[m[32m    """Return a public URL or a short-lived signed URL for our private bucket."""[m
[32m+[m[32m    if not image_url:[m
[32m+[m[32m        return None[m
[32m+[m[32m    base = current_app.config.get("SUPABASE_URL", "").rstrip("/")[m
[32m+[m[32m    bucket = current_app.config.get("SUPABASE_QUESTION_BUCKET", "").strip()[m
[32m+[m[32m    parsed = urlsplit(image_url)[m
[32m+[m[32m    prefix = f"/storage/v1/object/public/{bucket}/"[m
[32m+[m[32m    if not base or not bucket or parsed.scheme != "https" or parsed.netloc != urlsplit(base).netloc or not parsed.path.startswith(prefix):[m
[32m+[m[32m        return image_url[m
[32m+[m[32m    if current_app.config.get("SUPABASE_QUESTION_BUCKET_PUBLIC", True):[m
[32m+[m[32m        return image_url[m
[32m+[m[32m    cache=current_app.extensions.setdefault("question_image_signed_urls", {})[m
[32m+[m[32m    cached=cache.get(image_url)[m
[32m+[m[32m    if cached and cached[0]>time.monotonic():[m
[32m+[m[32m        return cached[1][m
[32m+[m[32m    key = current_app.config.get("SUPABASE_SECRET_KEY", "")[m
[32m+[m[32m    if not key:[m
[32m+[m[32m        current_app.logger.warning("question_image_sign_failed reason=missing_server_key")[m
[32m+[m[32m        return None[m
[32m+[m[32m    path = parsed.path[len(prefix):][m
[32m+[m[32m    if not path or ".." in unquote(path).split("/"):[m
[32m+[m[32m        return None[m
[32m+[m[32m    endpoint = f"{base}/storage/v1/object/sign/{quote(bucket)}/{path}"[m
[32m+[m[32m    request = Request(endpoint, data=json.dumps({"expiresIn": 3600}).encode(),[m
[32m+[m[32m                      headers=_storage_headers(key,"application/json"), method="POST")[m
[32m+[m[32m    try:[m
[32m+[m[32m        with urlopen(request, timeout=10) as response:[m
[32m+[m[32m            signed = json.load(response).get("signedURL")[m
[32m+[m[32m        if not isinstance(signed, str) or not signed.startswith(("/storage/v1/object/sign/", "/object/sign/")):[m
[32m+[m[32m            raise ValueError("invalid_signed_url")[m
[32m+[m[32m        download=base + ("/storage/v1" if signed.startswith("/object/") else "") + signed[m
[32m+[m[32m        if len(cache)>=1024:cache.clear()[m
[32m+[m[32m        cache[image_url]=(time.monotonic()+3300,download)[m
[32m+[m[32m        return download[m
[32m+[m[32m    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:[m
[32m+[m[32m        current_app.logger.warning("question_image_sign_failed reason=%s status=%s",[m
[32m+[m[32m                                   type(error).__name__, getattr(error, "code", None))[m
[32m+[m[32m        return None[m
[32m+[m
[32m+[m
 def _jpeg(raw):[m
     if not raw or len(raw) > 4 * 1024 * 1024:[m
         raise ValueError("Изображение должно быть не больше 4 МБ")[m
[36m@@ -56,10 +101,8 @@[m [mdef upload_question_image(raw):[m
     image = _jpeg(raw)[m
     path = f"{g.user_id}/{uuid4().hex}.jpg"[m
     endpoint = f"{base}/storage/v1/object/{bucket}/{quote(path, safe='/')}"[m
[31m-    req = Request(endpoint, data=image, headers={[m
[31m-        "apikey": key,[m
[31m-        "Content-Type": "image/jpeg", "x-upsert": "false",[m
[31m-    }, method="POST")[m
[32m+[m[32m    req = Request(endpoint, data=image,[m
[32m+[m[32m                  headers={**_storage_headers(key,"image/jpeg"),"x-upsert":"false"}, method="POST")[m
     try:[m
         with urlopen(req, timeout=20):[m
             pass[m

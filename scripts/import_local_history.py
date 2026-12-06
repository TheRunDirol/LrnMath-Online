"""Preview or explicitly back up and import local SQLite history as unverified."""
import argparse
import json
import os
import sqlite3
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import keyring
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def collect(path):
    connection=sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro",uri=True)
    connection.row_factory=sqlite3.Row
    data=[]
    profile=connection.execute("SELECT * FROM profile WHERE id=1").fetchone()
    if profile:
        data.append(("profile",dict(profile)))
    for table in ("attempts","exams","notes","progress","settings"):
        try:rows=connection.execute(f"SELECT * FROM {table}").fetchall()
        except sqlite3.Error:continue
        data.extend((table,dict(row)) for row in rows)
    connection.close()
    return data


def make_backup(source,destination):
    if source.resolve()==destination.resolve():
        raise ValueError("Резервная копия должна быть отдельным файлом")
    if destination.exists():
        raise FileExistsError(f"Резервная копия уже существует: {destination}")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(source) as original, sqlite3.connect(destination) as backup:
        original.backup(backup)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite",required=True,type=Path,help="Путь к локальной базе SQLite")
    parser.add_argument("--preview",action="store_true",help="Только показать объём переноса")
    parser.add_argument("--apply",action="store_true",help="Выполнить перенос после резервного копирования")
    parser.add_argument("--consent",action="store_true",help="Подтверждаю перенос личной истории в облачный аккаунт")
    parser.add_argument("--backup",type=Path,help="Путь резервной копии SQLite")
    args=parser.parse_args()
    if not args.sqlite.is_file():raise SystemExit("Файл SQLite не найден")
    records=collect(args.sqlite)
    source_hash=hashlib.sha256(args.sqlite.read_bytes()).hexdigest()
    summary={}
    for kind,_ in records:summary[kind]=summary.get(kind,0)+1
    print(json.dumps({"sqlite":str(args.sqlite.resolve()),"records":summary,"total":len(records),"xp_policy":"непроверенная история переносится без начисления облачного XP"},ensure_ascii=False,indent=2))
    if not args.apply:return
    if not args.consent:raise SystemExit("Для переноса необходимо явно указать --consent")
    api=os.getenv("LRNMATH_API_URL","").rstrip("/")
    raw=keyring.get_password("LrnMath Online","session")
    if not api or not raw:raise SystemExit("Настройте LRNMATH_API_URL и войдите в Desktop под нужным аккаунтом")
    session=json.loads(raw)
    token=session.get("access_token")
    if not token:raise SystemExit("В сохранённой сессии нет access token")
    supabase_url=os.getenv("SUPABASE_URL","").rstrip("/")
    anon_key=os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY","")
    expires_at=float(session.get("expires_at",0) or 0)
    if expires_at<=datetime.now(timezone.utc).timestamp()+60:
        if not supabase_url or not anon_key or not session.get("refresh_token"):
            raise SystemExit("Сессия истекла; проверьте SUPABASE_URL и SUPABASE_PUBLISHABLE_KEY, затем войдите повторно")
        refreshed=requests.post(supabase_url+"/auth/v1/token?grant_type=refresh_token",
            json={"refresh_token":session["refresh_token"]},headers={"apikey":anon_key,"Content-Type":"application/json"},timeout=15)
        refreshed.raise_for_status();session=refreshed.json()
        session={name:session[name] for name in ("access_token","refresh_token","expires_at","expires_in","token_type") if name in session}
        keyring.set_password("LrnMath Online","session",json.dumps(session))
        token=session.get("access_token")
        if not token:raise SystemExit("Supabase не вернул действующий access token")
    backup=args.backup or args.sqlite.with_name(args.sqlite.stem+"-before-online-import-"+datetime.now().strftime("%Y%m%d-%H%M%S")+args.sqlite.suffix)
    make_backup(args.sqlite,backup)
    print("Резервная копия:",backup.resolve())
    # Hash and import the exact SQLite snapshot that was backed up. This also
    # captures committed WAL contents instead of hashing only the main DB file.
    records=collect(backup)
    source_hash=hashlib.sha256(backup.read_bytes()).hexdigest()
    batches=[records[i:i+500] for i in range(0,len(records),500)]
    total=0
    for batch in batches:
        payload=[]
        for kind,row in batch:
            identity=row.get("id",row.get("key",json.dumps(row,ensure_ascii=False,sort_keys=True)))
            digest=hashlib.sha256(f"{kind}:{identity}".encode("utf-8")).hexdigest()
            payload.append({"id":digest,"type":kind,"payload":row})
        response=requests.post(api+"/sync/import-history",json={"records":payload,"source_hash":source_hash,"is_last":batch is batches[-1]},headers={"Authorization":"Bearer "+token},timeout=30)
        response.raise_for_status()
        total+=response.json().get("imported",0)
    print(json.dumps({"imported":total,"backup":str(backup.resolve()),"status":"complete"},ensure_ascii=False))


if __name__=="__main__":
    main()

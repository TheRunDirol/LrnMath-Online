"""Focused tests for the Desktop snapshot and shared assessment engine."""
import json
import sqlite3
from pathlib import Path

from core.catalog import CatalogStore
from core.lesson_ids import stable_id
from core.questions import check_question_answer, questions_for_topic


SUBJECT=json.loads((Path(__file__).resolve().parents[1]/"data"/"subjects.json").read_text(encoding="utf-8"))[0]
TOPIC=SUBJECT["topics"][0]


def question(qid="remote-one",prompt="Удалённое задание",kind="short_text",answer="готово"):
    return dict(id=qid,subject=SUBJECT["name"],subject_id=stable_id(SUBJECT["name"]),
                topic=TOPIC,topic_id=stable_id(TOPIC),prompt=prompt,answer_type=kind,
                answer_key=answer,options=[],formulas=[],difficulty="medium")


def test_catalog_merges_updates_and_archives_without_duplicates():
    store=CatalogStore(sqlite3.connect(":memory:"))
    local=questions_for_topic(SUBJECT["name"],TOPIC)
    first=question()
    assert store.apply({"questions":[first],"exams":[]})["questions"]==1
    merged=store.questions_for_topic(SUBJECT["name"],TOPIC)
    assert len(merged)==len({q.id for q in local}|{first["id"]})
    assert next(q for q in merged if q.id==first["id"]).prompt==first["prompt"]
    changed=question(prompt="Исправленное задание")
    assert store.apply({"questions":[changed],"exams":[]})["updated"]==1
    assert next(q for q in store.questions_for_topic(SUBJECT["name"],TOPIC) if q.id==first["id"]).prompt==changed["prompt"]
    assert store.apply({"questions":[],"exams":[]})["archived"]==1
    assert {q.id for q in store.questions_for_topic(SUBJECT["name"],TOPIC)}=={q.id for q in local}


def test_matching_and_exam_snapshot_versions():
    store=CatalogStore(sqlite3.connect(":memory:"))
    matching=question(kind="matching",answer={"лево":"право","верх":"низ"})
    exam=dict(id="exam-one",subject_id=stable_id(SUBJECT["name"]),title="Проверка",
              question_ids=[matching["id"]],question_count=1,duration_minutes=10,shuffle=False,
              version="server-v1")
    store.apply({"questions":[matching],"exams":[exam]})
    actual=next(q for q in store.questions_for_topic(SUBJECT["name"],TOPIC) if q.id==matching["id"])
    assert check_question_answer(actual,{"лево":"право","верх":"низ"})
    assert not check_question_answer(actual,{"лево":"низ","верх":"право"})
    old=store.exams_for_subject(SUBJECT["name"])[0]
    changed=question(qid="remote-one",prompt="Исправлено")
    exam["version"]="server-v2"
    store.apply({"questions":[changed],"exams":[exam]})
    assert store.exams_for_subject(SUBJECT["name"])[0]["version"]!=old["version"]
    exam["title"]="Новая версия"
    exam["version"]="server-v3"
    store.apply({"questions":[changed],"exams":[exam]})
    new=store.exams_for_subject(SUBJECT["name"])[0]
    assert old["title"]=="Проверка" and new["title"]=="Новая версия"
    assert old["version"]!=new["version"]


def test_rejects_unknown_subject_and_duplicate_ids():
    store=CatalogStore(sqlite3.connect(":memory:"))
    invalid=question();invalid["topic_id"]="other"
    store.apply({"questions":[invalid],"exams":[]})
    assert all(q.id!="remote-one" for q in store.questions_for_topic(SUBJECT["name"],TOPIC))
    import pytest
    with pytest.raises(ValueError,match="повторяющийся ID"):
        store.apply({"questions":[question(),question()],"exams":[]})


def test_catalog_keeps_local_question_on_id_collision_and_uses_topic_ids():
    local=questions_for_topic(SUBJECT["name"],TOPIC)
    assert local
    store=CatalogStore(sqlite3.connect(":memory:"))
    collision=question(qid=local[0].id,prompt="Не заменять локальный вопрос")
    renamed=question(qid="remote-renamed",prompt="Вопрос из общего банка")
    renamed["subject"]="Старое название дисциплины"
    renamed["topic"]="Старое название темы"
    result=store.apply({"questions":[collision,renamed],"exams":[]})
    merged={item.id:item for item in store.questions_for_topic(SUBJECT["name"],TOPIC)}
    assert merged[local[0].id].prompt==local[0].prompt
    assert merged["remote-renamed"].prompt==renamed["prompt"]
    assert result["skipped"]=={"local_id_collision":1}


def test_published_exam_uses_server_result_without_answer_key(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    import time
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from ui.exam_page import ExamPage, SCALE
    from core.exam_rules import grade_for
    app=QApplication.instance() or QApplication([])
    db=Database(":memory:")
    exam=dict(id="exam-one",subject_id=stable_id(SUBJECT["name"]),title="Экзамен сайта",
              question_ids=["remote-one","remote-three"],question_count=2,duration_minutes=10,
              pass_points=50,max_points=100,shuffle=False)
    CatalogStore(db.conn).apply({"questions":[],"exams":[exam]})
    calls=[]
    def api_request(method,path,payload=None,headers=None):
        calls.append(path)
        if path.endswith("/start"):
            return {"id":"12345678-1234-1234-1234-123456789012","questions":[
                {"id":"remote-one","topic_id":stable_id(TOPIC),"question_text":"Удалённое задание",
                 "question_type":"short_text","options":[],"points":1},
                {"id":"remote-three","topic_id":stable_id(TOPIC),"question_text":"Тяжёлое задание",
                 "question_type":"short_text","options":[],"points":3}],"deadline":None}
        assert payload["answers"]==[{"question_id":"remote-one","answer":"готово"},
                                     {"question_id":"remote-three","answer":"ошибка"}]
        return {"correct_answers":1,"score":50,"exam_points":25,"passed":False,
                "details":[{"question_id":"remote-one","is_correct":True,"explanation":"Проверено сервером"},
                           {"question_id":"remote-three","is_correct":False,"explanation":"Проверено сервером"}]}
    page=ExamPage(db,SUBJECT["name"],online_client=SimpleNamespace(api_request=api_request))
    assert page.catalog.exams_for_subject(SUBJECT["name"])[0]["title"]=="Экзамен сайта"
    page.start_published_exam(exam)
    deadline=time.monotonic()+3
    while page.session_widget is None and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    assert page.session_widget is not None
    assert page.session_widget.questions[0].id=="remote-one"
    assert page.session_widget.questions[0].expected_answer is None
    assert page.session_widget.session["exam_definition"]["id"]=="exam-one"
    old_version=page.session_widget.session["exam_definition"]["version"]
    CatalogStore(db.conn).apply({"questions":[],"exams":[]})
    assert page.session_widget.questions[0].id=="remote-one"
    assert CatalogStore(db.conn).exams_for_subject(SUBJECT["name"])==[]
    page.session_widget.answer_field.input_control.setText("готово")
    page.session_widget.go_to(1)
    page.session_widget.answer_field.input_control.setText("ошибка")
    page.finish_exam()
    deadline=time.monotonic()+3
    while page.session_widget.result is None and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    assert page.session_widget.result["score"]==25
    assert page.session_widget.result["percent"]==50
    assert grade_for(25,100,SCALE)==2
    assert page.session_widget.result["grade"]==3
    assert page.session_widget.result["passed"] is False
    assert calls==["/exams/exam-one/start","/exams/submit"]
    assert db.conn.execute("SELECT COUNT(*) FROM online_outbox WHERE event_type='exam'").fetchone()[0]==0
    saved=db.exam_history(SUBJECT["name"])[0]["results"]
    if isinstance(saved,str):saved=json.loads(saved)
    assert db.exam_history(SUBJECT["name"])[0]["grade"]==3
    assert saved[0]["exam_version"]==old_version
    assert "expected" not in saved[0]
    assert saved[0]["exam_title"]=="Экзамен сайта"
    while page.exam_worker is not None and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    page.session_widget.shutdown();page.close();db.conn.close()


def test_website_exam_restores_saved_attempt_and_old_version(monkeypatch,tmp_path):
    import time
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from core.assessment_store import AssessmentStore
    from ui.exam_page import ExamPage
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    app=QApplication.instance() or QApplication([])
    path=tmp_path/"resume.sqlite3"
    db=Database(path)
    exam=dict(id="exam-one",subject_id=stable_id(SUBJECT["name"]),title="Экзамен сайта",
              question_ids=["remote-one"],question_count=1,duration_minutes=10,
              pass_points=1,max_points=1,shuffle=False,version="server-old")
    CatalogStore(db.conn).apply({"questions":[],"exams":[exam]})
    response={"id":"12345678-1234-1234-1234-123456789012","version":"server-old",
              "questions":[{"id":"remote-one","topic_id":stable_id(TOPIC),
                            "question_text":"Сохранённый вопрос","question_type":"short_text",
                            "options":[],"points":1}],"deadline":None}
    client=SimpleNamespace(api_request=lambda *args,**kwargs:response)
    page=ExamPage(db,SUBJECT["name"],online_client=client)
    page.start_published_exam(exam)
    deadline=time.monotonic()+3
    while (page.session_widget is None or page.exam_worker is not None) and time.monotonic()<deadline:
        app.processEvents();time.sleep(.01)
    assert page.session_widget is not None
    page.session_widget.answer_field.input_control.setText("мой ответ")
    page.session_widget._save_session()
    original=page.session_widget.session
    assert AssessmentStore(db).load_session("exam",SUBJECT["name"],source=original["source"])
    stale={**original,"source":"website:aaa","server_attempt_id":None,"created_at":"2000-01-01"}
    AssessmentStore(db).save_session(stale)
    CatalogStore(db.conn).apply({"questions":[],"exams":[{**exam,"version":"server-new"}]})
    page.session_widget.shutdown();page.close();page.deleteLater();app.processEvents();db.conn.close()
    reopened=Database(path)
    restored=ExamPage(reopened,SUBJECT["name"],online_client=client)
    assert restored.session_widget is not None
    assert restored.session_widget.session["session_id"]==original["session_id"]
    assert restored.session_widget.session["server_attempt_id"]==original["server_attempt_id"]
    assert restored.session_widget.answers["remote-one"]=="мой ответ"
    assert restored.current_definition["version"]=="server-old"
    assert restored.catalog.exams_for_subject(SUBJECT["name"])[0]["version"]=="server-new"
    restored.session_widget.shutdown();restored.close();reopened.conn.close()


def test_exam_worker_survives_page_destruction_during_request(monkeypatch):
    import threading
    import time
    from types import SimpleNamespace
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from ui.exam_page import ExamPage, active_exam_requests
    from ui.main_window import MainWindow
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    app=QApplication.instance() or QApplication([])
    db=Database(":memory:")
    exam=dict(id="exam-one",subject_id=stable_id(SUBJECT["name"]),title="Экзамен сайта",
              question_ids=["remote-one"],question_count=1,duration_minutes=10,
              pass_points=1,max_points=1,shuffle=False,version="v1")
    CatalogStore(db.conn).apply({"questions":[],"exams":[exam]})
    started=threading.Event();release=threading.Event()
    def request(*args,**kwargs):
        started.set()
        assert release.wait(3)
        return {"id":"12345678-1234-1234-1234-123456789012","questions":[]}
    page=ExamPage(db,SUBJECT["name"],online_client=SimpleNamespace(api_request=request))
    page.start_published_exam(exam)
    assert started.wait(2)
    worker=page.exam_worker
    page.close();page.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert worker.isRunning() and worker in active_exam_requests()
    assert worker in MainWindow._active_background_workers(SimpleNamespace(findChildren=lambda kind:[]))
    release.set()
    deadline=time.monotonic()+3
    while worker in active_exam_requests() and time.monotonic()<deadline:
        app.processEvents();time.sleep(.01)
    assert worker not in active_exam_requests()
    db.conn.close()


def test_desktop_exam_inputs_match_server_answer_types(monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from core.questions import Question
    from server.app.routes import check_answer
    from ui.assessment import _answer_input
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    app=QApplication.instance() or QApplication([])
    options=({"id":1,"text":"да"},{"id":2,"text":"нет"})
    cases=(
        ("choice","да",lambda field:field.input_control[0].setChecked(True)),
        ("multi_choice",["да","нет"],lambda field:[item.setChecked(True) for item in field.input_control]),
        ("numeric","2",lambda field:field.input_control.setText("2,0")),
        ("short_text","два слова",lambda field:field.input_control.setText(" ДВА   СЛОВА ")),
        ("matching",{"лево":"право","верх":"низ"},
         lambda field:[combo.setCurrentIndex(combo.findData(value)) for combo,value in
                       zip(field.input_control,("право","низ"))]),
        ("fill_blank",["один","два"],
         lambda field:[item.setText(value) for item,value in zip(field.input_control,("один","два"))]),
    )
    for kind,expected,fill in cases:
        question=Question(id="exam-"+kind,subject=SUBJECT["name"],topic=TOPIC,
                          prompt="{{blank}} + {{blank}}" if kind=="fill_blank" else kind,
                          answer_type=kind,expected_answer=None,explanation="",
                          options=options if kind in {"choice","multi_choice"} else (),
                          visualization={"match_prompts":["лево","верх"],
                                         "match_choices":["низ","право"]} if kind=="matching" else None,
                          source="server_exam")
        field=_answer_input(question)
        fill(field)
        submitted=field.answer()
        server_question=SimpleNamespace(id=question.id,question_type=kind)
        key=SimpleNamespace(answer=expected,validator="numeric:1e-6")
        assert check_answer(server_question,submitted,key=key,pinned_options=list(options)),kind
        field.deleteLater()
    app.processEvents()


def test_long_question_graph_and_image_use_scrollable_content(monkeypatch,tmp_path):
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    from PySide6.QtGui import QPixmap, QColor
    from PySide6.QtWidgets import QApplication, QScrollArea
    from core.questions import Question
    from database.db import Database
    from ui.assessment import AssessmentSessionWidget, QuestionImage
    from ui.question_content import GraphMaterial
    app=QApplication.instance() or QApplication([])
    media=tmp_path/"catalog_media";media.mkdir()
    path=media/"sample.png";pixmap=QPixmap(800,400);pixmap.fill(QColor("red"));assert pixmap.save(str(path))
    q=Question(id="visual-one",subject=SUBJECT["name"],topic=TOPIC,prompt="Длинное условие "*150,
               answer_type="short_text",expected_answer="да",explanation="",
               image=str(path),materials=({"type":"graph","points":[[-2,4],[0,0],[2,4]],
                                            "expression":"x*x","x_min":-2,"x_max":2},))
    db=Database(":memory:")
    widget=AssessmentSessionWidget(db,[q],mode="practice",subject=q.subject,topic=q.topic)
    widget.resize(700,500);widget.show();app.processEvents()
    graphs=widget.findChildren(GraphMaterial);images=widget.findChildren(QuestionImage)
    assert len(graphs)==1 and graphs[0].height()>=290
    assert len(images)==1 and images[0].pixmap().width()<=800
    assert widget.findChildren(QScrollArea)
    widget.shutdown();widget.close();db.conn.close()


def test_supabase_image_is_cached_for_offline_use(monkeypatch,tmp_path):
    from types import SimpleNamespace
    from core.online_client import OnlineClient
    class Response:
        status_code=200
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def raise_for_status(self):pass
        def iter_content(self,size):yield b"image-data"
    monkeypatch.setattr("core.online_client.requests.get",lambda *a,**k:Response())
    client=SimpleNamespace(database=SimpleNamespace(path=str(tmp_path/"account.sqlite")),
                           supabase_url="https://example.supabase.co")
    payload={"questions":[{"id":"image-one","image_url":"https://example.supabase.co/storage/v1/object/public/questions/one.png"}]}
    OnlineClient._cache_catalog_media(client,payload)
    assert Path(payload["questions"][0]["image_path"]).read_bytes()==b"image-data"


def test_missing_image_does_not_drop_catalog_question(monkeypatch,tmp_path):
    from types import SimpleNamespace
    import requests
    from core.online_client import OnlineClient
    client=SimpleNamespace(database=SimpleNamespace(path=str(tmp_path/"account.sqlite")),
                           supabase_url="https://example.supabase.co")
    monkeypatch.setattr("core.online_client.requests.get",
                        lambda *args,**kwargs:(_ for _ in ()).throw(requests.HTTPError("missing")))
    row=question(qid="missing-image")
    row["image_url"]="https://example.supabase.co/storage/v1/object/public/questions/missing.png"
    payload={"questions":[row],"exams":[]}
    OnlineClient._cache_catalog_media(client,payload)
    assert CatalogStore(sqlite3.connect(":memory:")).apply(payload)["questions"]==1


def test_cloud_attempt_replay_is_idempotent_and_updates_question_state():
    from types import SimpleNamespace
    from database.db import Database
    from core.online_client import OnlineClient
    db=Database(":memory:")
    client=OnlineClient.__new__(OnlineClient);client.conn=db.conn;client.database=db
    activity={"id":"event-1","type":"attempt","payload":{"verification":"server_checked",
        "subject":SUBJECT["name"],"topic":TOPIC,"prompt":"cloud","answer":"ok",
        "question_id":"published-question","is_correct":True}}
    OnlineClient._apply_cloud_changes(client,{"next_cursor":1,"activities":[activity]})
    OnlineClient._apply_cloud_changes(client,{"next_cursor":1,"activities":[activity]})
    key=f"topic_question_progress:{stable_id(SUBJECT['name'])}:{stable_id(TOPIC)}"
    assert db.get_json_setting(key)=={"published-question":True}
    assert db.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]==1
    activity={**activity,"id":"event-2","payload":{**activity["payload"],"is_correct":False}}
    OnlineClient._apply_cloud_changes(client,{"next_cursor":2,"activities":[activity]})
    assert db.get_json_setting(key)=={"published-question":False}
    assert db.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]==2
    db.conn.close()


def test_question_image_conversion_preserves_aspect_ratio():
    from io import BytesIO
    from PIL import Image
    from server.app.question_storage import _jpeg
    source=BytesIO();Image.new("RGB",(600,300)).save(source,format="PNG")
    with Image.open(BytesIO(_jpeg(source.getvalue()))) as image:
        assert image.size==(600,300)


def test_private_question_image_is_signed_without_persisting_token(monkeypatch,tmp_path):
    from io import BytesIO
    from types import SimpleNamespace
    from server.app import create_app
    from server.app.question_storage import question_image_download_url
    from core.online_client import OnlineClient
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite://",
                    "SUPABASE_URL":"https://example.supabase.co",
                    "SUPABASE_QUESTION_BUCKET":"questions",
                    "SUPABASE_QUESTION_BUCKET_PUBLIC":False,
                    "SUPABASE_SECRET_KEY":"server-secret"})
    canonical="https://example.supabase.co/storage/v1/object/public/questions/one.png"
    def signed(request,timeout):
        assert request.full_url=="https://example.supabase.co/storage/v1/object/sign/questions/one.png"
        assert request.headers["Apikey"]=="server-secret"
        return BytesIO(b'{"signedURL":"/storage/v1/object/sign/questions/one.png?token=private-token"}')
    monkeypatch.setattr("server.app.question_storage.urlopen",signed)
    with app.app_context():
        download=question_image_download_url(canonical)
        assert "token=private-token" in download
        assert question_image_download_url("https://other.invalid/image.png")=="https://other.invalid/image.png"
        app.config["SUPABASE_QUESTION_BUCKET"]=""
        assert question_image_download_url(canonical)==canonical
    class Response:
        status_code=200
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def raise_for_status(self):pass
        def iter_content(self,size):yield b"image-data"
    downloads=[]
    monkeypatch.setattr("core.online_client.requests.get",lambda url,**kwargs:(downloads.append(url),Response())[1])
    client=SimpleNamespace(database=SimpleNamespace(path=str(tmp_path/"account.sqlite")),
                           supabase_url="https://example.supabase.co")
    payload={"questions":[{"id":"image-one","image_url":canonical,"image_download_url":download}]}
    OnlineClient._cache_catalog_media(client,payload)
    assert downloads==[download]
    assert "image_download_url" not in payload["questions"][0]
    assert "private-token" not in json.dumps(payload)
    assert Path(payload["questions"][0]["image_path"]).read_bytes()==b"image-data"
    cached={"questions":[{"id":"image-one","image_url":canonical,"image_download_url":None}]}
    OnlineClient._cache_catalog_media(client,cached)
    assert cached["questions"][0]["image_path"]==payload["questions"][0]["image_path"]
    missing={"questions":[{"id":"image-two","image_url":canonical.replace("one", "two"),"image_download_url":None}]}
    OnlineClient._cache_catalog_media(client,missing)
    assert "image_path" not in missing["questions"][0]
    store=CatalogStore(sqlite3.connect(":memory:"))
    first=question(qid="image-one");first.update(image_url=canonical,image_path=payload["questions"][0]["image_path"])
    assert store.apply({"questions":[first],"exams":[]})["created"]==1
    rotated={"questions":[dict(first,image_download_url=download.replace("private-token","rotated-token"))]}
    OnlineClient._cache_catalog_media(client,rotated)
    assert store.apply({"questions":rotated["questions"],"exams":[]})["updated"]==0


def test_signed_question_image_rejects_foreign_host_and_substituted_path(monkeypatch,caplog):
    from io import BytesIO
    from server.app import create_app
    from server.app.question_storage import question_image_download_url
    monkeypatch.delenv("SUPABASE_QUESTION_BUCKET_PUBLIC",raising=False)
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite://",
                    "SUPABASE_URL":"https://example.supabase.co",
                    "SUPABASE_QUESTION_BUCKET":"questions",
                    "SUPABASE_SECRET_KEY":"sb_secret_test_value"})
    assert app.config["SUPABASE_QUESTION_BUCKET_PUBLIC"] is False
    canonical="https://example.supabase.co/storage/v1/object/public/questions/one.png"
    signed={"url":""}
    def response(request,timeout):
        assert request.headers["Apikey"]=="sb_secret_test_value"
        assert "Authorization" not in request.headers
        return BytesIO(json.dumps({"signedURL":signed["url"]}).encode())
    monkeypatch.setattr("server.app.question_storage.urlopen",response)
    bad_urls=(
        "https://external.invalid/storage/v1/object/sign/questions/one.png?token=private-token",
        "http://example.supabase.co/storage/v1/object/sign/questions/one.png?token=private-token",
        "/storage/v1/object/sign/other/one.png?token=private-token",
        "/storage/v1/object/sign/questions/two.png?token=private-token",
        "/storage/v1/object/sign/questions/../one.png?token=private-token",
    )
    with app.app_context(), caplog.at_level("WARNING"):
        for url in bad_urls:
            signed["url"]=url
            assert question_image_download_url(canonical) is None
        signed["url"]="https://example.supabase.co/storage/v1/object/sign/questions/one.png?token=valid-token"
        assert question_image_download_url(canonical)==signed["url"]
    assert "sb_secret_test_value" not in caplog.text
    assert "private-token" not in caplog.text


def test_legacy_storage_key_adds_bearer_header():
    from server.app.question_storage import _storage_headers
    key="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.signature"
    assert _storage_headers(key,"application/json")=={
        "apikey":key,"Authorization":"Bearer "+key,"Content-Type":"application/json"}
    modern=_storage_headers("sb_secret_test_value","application/json")
    assert "Authorization" not in modern


def test_mixed_practice_selection_counts_deduplication_and_archive(monkeypatch):
    from core.questions import Question, select_practice_questions
    local=[Question(id=f"local-{n}",subject=SUBJECT["name"],topic=TOPIC,prompt=f"Local {n}",
                    answer_type="short_text",expected_answer="ok",explanation="") for n in range(10)]
    monkeypatch.setattr("core.catalog.bundled_questions_for_topic",
                        lambda subject,topic:local if (subject,topic)==(SUBJECT["name"],TOPIC) else [])
    store=CatalogStore(sqlite3.connect(":memory:"))
    cloud=[question(qid=f"cloud-{n}") for n in range(10)]
    assert store.apply({"questions":cloud,"exams":[]})["created"]==10
    bank=store.questions_for_topic(SUBJECT["name"],TOPIC)
    assert len(bank)==20
    for _ in range(8):
        selected=select_practice_questions(bank)
        assert len(selected)==len({item.id for item in selected})==15
        assert {item.source for item in selected}=={"local","cloud"}
    assert len({tuple(sorted(item.id for item in select_practice_questions(bank))) for _ in range(8)})>1
    collision=question(qid="local-0")
    result=store.apply({"questions":cloud[:4]+[collision],"exams":[]})
    assert result["archived"]==6 and result["skipped"]=={"local_id_collision":1}
    assert len(store.questions_for_topic(SUBJECT["name"],TOPIC))==14
    monkeypatch.setattr("core.catalog.bundled_questions_for_topic",
                        lambda subject,topic:local[:5] if (subject,topic)==(SUBJECT["name"],TOPIC) else [])
    bank=store.questions_for_topic(SUBJECT["name"],TOPIC)
    assert len(select_practice_questions(bank))==9
    exam=Question(id="exam-only",subject=SUBJECT["name"],topic=TOPIC,prompt="Exam",
                  answer_type="short_text",expected_answer="ok",explanation="",source="server_exam")
    assert len(select_practice_questions(bank+[exam,bank[0]]))==9


def test_navigation_rebuilds_after_catalog_update_without_changing_active_attempt(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    from PySide6.QtWidgets import QApplication
    from core.questions import Question
    from database.db import Database
    from ui.assessment import AssessmentSessionWidget
    app=QApplication.instance() or QApplication([])
    db=Database(":memory:")
    local=Question(id="local",subject=SUBJECT["name"],topic=TOPIC,prompt="Local",
                   answer_type="short_text",expected_answer="ok",explanation="")
    cloud=Question(id="cloud",subject=SUBJECT["name"],topic=TOPIC,prompt="Cloud",
                   answer_type="short_text",expected_answer="ok",explanation="",source="cloud")
    widget=AssessmentSessionWidget(db,[local],mode="practice",subject=SUBJECT["name"],topic=TOPIC)
    widget.resize(760,560);widget.show();app.processEvents()
    original=widget.session["session_id"]
    widget.answer_field.input_control.setText("ok")
    assert widget.answers=={"local":"ok"}
    widget.source_questions=[local,cloud]
    assert len(widget.questions)==len(widget.nav_buttons)==1
    assert widget.session["session_id"]==original
    assert widget.answers=={"local":"ok"}
    widget.finish_session();app.processEvents()
    from PySide6.QtWidgets import QPushButton
    result_page=widget.pages.currentWidget()
    repeat=next(button for button in result_page.findChildren(QPushButton)
                if button.text().endswith("Повторить тест"))
    repeat.click();app.processEvents()
    assert {item.id for item in widget.questions}=={"local","cloud"}
    assert len(widget.nav_buttons)==2 and widget.progress_bar.maximum()==2
    assert widget.navigation_scroll.width()>=166
    for button in widget.nav_buttons:
        assert button.isVisible() and button.mapTo(widget.navigation_scroll.viewport(),button.rect().topLeft()).x()>=0
    widget.go_to(1);assert widget.current_label.text()=="Вопрос 2 из 2"
    assert widget.nav_buttons[1].styleSheet()!=widget.nav_buttons[0].styleSheet()
    widget.answers[widget.questions[1].id]="ok";widget._update_navigation()
    assert widget.nav_buttons[1].styleSheet()!=widget.nav_buttons[0].styleSheet()
    widget.shutdown();widget.close();db.conn.close()


def test_admin_publish_desktop_practice_archive_and_offline(monkeypatch,tmp_path):
    """Exercise the admin API, protected snapshot and the ordinary practice view."""
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from core.online_client import OnlineClient
    from server.app import create_app, routes
    from server.app.extensions import db as server_db
    from server.app.models import Profile, Question as ServerQuestion, QuestionAnswerKey
    from ui.main_window import MainWindow

    monkeypatch.setenv("QT_QPA_PLATFORM","offscreen")
    qt=QApplication.instance() or QApplication([])
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite://",
                    "RATELIMIT_ENABLED":False,"SUPABASE_JWKS_URL":"test-jwks"})
    app.extensions["supabase_jwks"]=SimpleNamespace(
        get_signing_key_from_jwt=lambda token:SimpleNamespace(key="test-key"))
    monkeypatch.setattr(routes.jwt,"decode",lambda token,*args,**kwargs:
        {"sub":"admin-id" if token=="admin-token" else "student-id",
         "email":"test@example.invalid","iss":"test-issuer","aud":"authenticated"})
    monkeypatch.setattr(routes,"_confirmed_supabase_session",lambda token,user_id:(True,None))
    headers=lambda token:{"Authorization":"Bearer "+token}
    with app.app_context():
        server_db.create_all()
        server_db.session.add_all([Profile(id="admin-id",email="admin@example.invalid",role="admin"),
                                   Profile(id="student-id",email="student@example.invalid",role="student")])
        server_db.session.commit()
        http=app.test_client()
        draft={"subject_id":stable_id(SUBJECT["name"]),"topic_id":stable_id(TOPIC),
               "question_text":"Опубликованное задание","question_type":"short_text",
               "answer_key":"готово","is_active":False}
        assert http.post("/api/v1/admin/questions",json=draft,headers=headers("student-token")).status_code==403
        assert http.post("/api/v1/admin/questions",json={**draft,"subject_id":"wrong"},
                         headers=headers("admin-token")).status_code==400
        assert http.post("/api/v1/admin/questions",json={**draft,"topic_id":"wrong"},
                         headers=headers("admin-token")).status_code==400
        invalid_choice={**draft,"question_type":"choice","options":["верный"],
                        "answer_key":"неверный","formulas":[{"type":"latex","latex":"x"}]}
        assert http.post("/api/v1/admin/questions",json=invalid_choice,
                         headers=headers("admin-token")).status_code==400
        created=http.post("/api/v1/admin/questions",json=draft,headers=headers("admin-token"))
        assert created.status_code==201
        qid=created.json["id"]
        assert server_db.session.get(ServerQuestion,qid).is_active is False
        assert server_db.session.get(QuestionAnswerKey,qid).answer=="готово"
        assert http.get("/api/v1/desktop/catalog").status_code==401
        assert http.get("/api/v1/desktop/catalog",headers=headers("student-token")).json["questions"]==[]

        published=http.patch(f"/api/v1/admin/questions/{qid}",json={"is_active":True},headers=headers("admin-token"))
        assert published.status_code==200
        assert server_db.session.get(ServerQuestion,qid).is_active is True
        assert qid in {row["id"] for row in http.get(f"/api/v1/topics/{stable_id(TOPIC)}/questions").json["items"]}
        api_result=http.get("/api/v1/desktop/catalog",headers=headers("student-token"))
        assert api_result.status_code==200
        assert api_result.json["total"]==1
        assert api_result.json["questions"][0]["answer_key"]=="готово"
        assert http.get("/api/v1/desktop/catalog?page=2&per_page=1",headers=headers("student-token")).status_code==400

        desktop_db=Database(tmp_path/"desktop.sqlite3")
        desktop_db.set_json_setting("online:active_user_id","student-id")
        online=OnlineClient(desktop_db,api_base="https://example.invalid/api/v1",
                            supabase_url="https://example.invalid",anon_key="sb_publishable_test")
        monkeypatch.setattr(online,"access_token",lambda: "student-token")
        monkeypatch.setattr(online,"get_profile",lambda cache=False:{"id":"student-id"})
        monkeypatch.setattr(online,"link_consent_granted",lambda:False)
        monkeypatch.setattr(online,"_cache_catalog_media",lambda payload:None)
        calls=[]
        def api_request(method,path,payload=None,params=None,headers=None):
            calls.append(path)
            response=http.get("/api/v1"+path,query_string=params,headers={"Authorization":"Bearer student-token"})
            assert response.status_code==200
            return response.json
        monkeypatch.setattr(online,"api_request",api_request)
        first=online.sync()
        assert calls==["/desktop/catalog","/desktop/flashcards"]
        assert (first["catalog"]["created"],first["catalog"]["questions"])==(1,1)
        assert desktop_db.conn.execute("SELECT COUNT(*) FROM desktop_catalog_questions").fetchone()[0]==1
        stub=SimpleNamespace(db=desktop_db,catalog=online.catalog,sound_manager=None,
                             show_mistakes=lambda **kw:None,show_subject=lambda *a:None,
                             learning_changed=lambda:None)
        practice=MainWindow.practice_workspace(stub,SUBJECT["name"],TOPIC)
        session=getattr(practice,"practice_session",practice)
        assert qid in {question.id for question in session.questions}
        assert any(question.source=="local" for question in session.questions)

        again=online.sync()
        assert again["catalog"]["created"]==again["catalog"]["updated"]==again["catalog"]["archived"]==0
        assert desktop_db.conn.execute("SELECT COUNT(*) FROM desktop_catalog_questions").fetchone()[0]==1
        second=http.post("/api/v1/admin/questions",json={**draft,"question_text":"Второй вопрос","is_active":True},
                         headers=headers("admin-token"))
        assert second.status_code==201
        pages=[http.get(f"/api/v1/desktop/catalog?page={page}&per_page=1",
                        headers=headers("student-token")) for page in (1,2)]
        assert all(response.status_code==200 for response in pages)
        assert [response.json["page"] for response in pages]==[1,2]
        assert all(response.json["pages"]==2 and response.json["total"]==2 for response in pages)
        assert {response.json["questions"][0]["id"] for response in pages}=={qid,second.json["id"]}
        enlarged=online.sync()
        assert (enlarged["catalog"]["created"],enlarged["catalog"]["questions"])==(1,2)
        monkeypatch.setattr(online,"api_request",lambda *args,**kwargs:(_ for _ in ()).throw(ConnectionError("offline")))
        assert qid in {question.id for question in online.catalog.questions_for_topic(SUBJECT["name"],TOPIC)}
        monkeypatch.setattr(online,"api_request",api_request)
        archived=http.delete(f"/api/v1/admin/questions/{qid}",headers=headers("admin-token"))
        assert archived.status_code==200
        after=online.sync()
        assert after["catalog"]["archived"]==1
        assert qid not in {question.id for question in online.catalog.questions_for_topic(SUBJECT["name"],TOPIC)}
        assert second.json["id"] in {question.id for question in online.catalog.questions_for_topic(SUBJECT["name"],TOPIC)}
        assert qid in {question.id for question in session.questions}
        session.shutdown();practice.close();desktop_db.conn.close()
        server_db.session.remove();server_db.drop_all()


def test_catalog_pagination_rejects_incomplete_snapshot():
    from core.online_client import OnlineClient
    from core.catalog import CatalogStore
    import pytest
    store=CatalogStore(sqlite3.connect(":memory:"))
    store.apply({"questions":[question()],"exams":[]})
    client=OnlineClient.__new__(OnlineClient)
    pages={1:{"questions":[question(qid="new")],"exams":[],"page":1,"pages":2,"total":2},
           2:{"questions":[question(qid="another")],"exams":[],"page":2,"pages":2,"total":2}}
    client.api_request=lambda _method,path,**kwargs: ({"items":[],"page":1,"pages":1,"total":0}
        if path=="/desktop/flashcards" else pages[kwargs["params"]["page"]])
    complete=client._fetch_catalog()
    assert {row["id"] for row in complete["questions"]}=={"new","another"}
    pages[2]={**pages[2],"page":1}
    with pytest.raises(ValueError,match="изменился"):
        client._fetch_catalog()
    assert "remote-one" in {q.id for q in store.questions_for_topic(SUBJECT["name"],TOPIC)}


def test_catalog_http_log_excludes_access_token(monkeypatch,caplog):
    import logging
    import threading
    from core.online_client import OnlineClient
    client=OnlineClient.__new__(OnlineClient)
    client.api_base="https://example.invalid/api/v1"
    client._cancel_requests=threading.Event()
    client._missing_route_until={}
    client.access_token=lambda force_refresh=False:"test-secret-jwt"
    class Response:
        status_code=200
        def json(self):return {"questions":[],"exams":[],"page":1,"pages":1,"total":0}
    monkeypatch.setattr("core.online_client.requests.request",lambda *a,**k:Response())
    with caplog.at_level(logging.INFO,logger="lrnmath.online"):
        client.api_request("GET","/desktop/catalog",params={"page":1,"per_page":200})
    assert "endpoint=/desktop/catalog status=200 page=1" in caplog.text
    assert "test-secret-jwt" not in caplog.text


def test_catalog_failure_does_not_block_outbox(monkeypatch):
    from core.online_client import OnlineAPIError, OnlineClient
    from database.db import Database
    db=Database(":memory:")
    db.set_json_setting("online:active_user_id","student-id")
    client=OnlineClient(db,api_base="https://example.invalid/api/v1",
                        supabase_url="https://example.invalid",anon_key="sb_publishable_test")
    monkeypatch.setattr(client,"access_token",lambda:"student-token")
    monkeypatch.setattr(client,"get_profile",lambda cache=False:{"id":"student-id"})
    monkeypatch.setattr(client,"link_consent_granted",lambda:True)
    monkeypatch.setattr(client,"_apply_cloud_changes",lambda cloud,**kwargs:None)
    monkeypatch.setattr(client,"_refresh_avatar_cache",lambda:None)
    event_id=client.queue_event("note",{"title":"test","body":"test"})
    calls=[]
    def request(method,path,payload=None,params=None,headers=None):
        calls.append(path)
        if path=="/desktop/catalog":raise OnlineAPIError("Маршрут отсутствует",404,"not_found")
        if path=="/flashcards/progress":return {"events":[]}
        if path=="/sync/push":return {"applied":[event_id],"receipts":{}}
        if path=="/sync/pull":return {"activities":[],"achievements":[]}
        if path=="/me/achievements":return {}
        raise AssertionError(path)
    monkeypatch.setattr(client,"api_request",request)
    result=client.sync()
    assert result["status"]=="online" and result["synced"]==1 and result["pending"]==0
    assert result["catalog"] is None
    assert calls[:4]==["/desktop/catalog","/flashcards/progress","/sync/push","/sync/pull"]
    db.conn.close()


def test_desktop_outbox_and_activity_cursor_are_isolated_per_account():
    from core.online_client import OnlineClient
    from database.db import Database
    db=Database(":memory:")
    client=OnlineClient(db,api_base="https://example.invalid/api/v1",
                        supabase_url="https://example.invalid",anon_key="sb_publishable_test")
    db.set_json_setting("online:active_user_id","account-a")
    first=client.queue_event("activity",{"test":"A"},event_id="shared-key")
    client._apply_cloud_changes({"next_cursor":100,"activities":[]},user_id="account-a")
    db.set_json_setting("online:active_user_id","account-b")
    second=client.queue_event("activity",{"test":"B"},event_id="shared-key")
    client._apply_cloud_changes({"next_cursor":7,"activities":[]},user_id="account-b")
    rows=db.conn.execute("SELECT event_id,owner_user_id,payload FROM online_outbox ORDER BY rowid").fetchall()
    cursor_a=db.conn.execute("SELECT value FROM online_sync_state WHERE key='activity_cursor:account-a'").fetchone()[0]
    cursor_b=db.conn.execute("SELECT value FROM online_sync_state WHERE key='activity_cursor:account-b'").fetchone()[0]
    assert first=="shared-key" and second!=first and len(second)<=128
    assert len(rows)==2 and {row["owner_user_id"] for row in rows}=={"account-a","account-b"}
    assert json.loads(rows[0]["payload"])["test"]=="A" and json.loads(rows[1]["payload"])["test"]=="B"
    assert cursor_a=="100" and cursor_b=="7"
    db.conn.close()


def test_exam_keys_stay_out_of_catalog_and_server_scores_weighted_answers(monkeypatch):
    from types import SimpleNamespace
    from server.app import create_app, routes
    from server.app.extensions import db
    from server.app.models import (Profile, Subject, Topic, Question, QuestionAnswerKey, QuestionOption,
                                   UserActivity,
                                   ExamDefinition, ExamQuestion)
    app=create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":"sqlite://",
                    "RATELIMIT_ENABLED":False,"SUPABASE_JWKS_URL":"test-jwks"})
    app.extensions["supabase_jwks"]=SimpleNamespace(
        get_signing_key_from_jwt=lambda token:SimpleNamespace(key="test-key"))
    monkeypatch.setattr(routes.jwt,"decode",lambda *args,**kwargs:
        {"sub":"student-id","email":"test@example.invalid","iss":"test-issuer","aud":"authenticated"})
    monkeypatch.setattr(routes,"_confirmed_supabase_session",lambda token,user_id:(True,None))
    headers={"Authorization":"Bearer student-token"}
    subject_id=stable_id(SUBJECT["name"]);topic_id=stable_id(TOPIC)
    with app.app_context():
        db.create_all()
        db.session.add_all([Profile(id="student-id",email="student@example.invalid",role="student"),
            Subject(id=subject_id,name=SUBJECT["name"]),
            Topic(id=topic_id,subject_id=subject_id,name=TOPIC)])
        for qid,points,answer in (("weighted-one",1,"да"),("weighted-three",3,"нет")):
            db.session.add(Question(id=qid,topic_id=topic_id,question_text=qid,
                                    question_type="short_text",points=points,is_active=True))
            db.session.add(QuestionAnswerKey(question_id=qid,answer=answer))
        db.session.add(ExamDefinition(id="exam-weighted",title="Весовой экзамен",description="",
                       subject_id=subject_id,topic_ids=[topic_id],question_count=2,duration_minutes=10,
                       pass_points=50,max_points=100,shuffle=False,archived=False))
        db.session.add_all([ExamQuestion(exam_id="exam-weighted",question_id=qid,position=index)
                            for index,qid in enumerate(("weighted-one","weighted-three"))])
        db.session.commit()
        http=app.test_client()
        catalog=http.get("/api/v1/desktop/catalog",headers=headers)
        assert catalog.status_code==200
        assert catalog.json["questions"]==[]
        assert catalog.json["exams"][0]["question_ids"]==["weighted-one","weighted-three"]
        started=http.post("/api/v1/exams/exam-weighted/start",headers=headers)
        assert started.status_code==201
        assert "answer" not in str(started.json)
        old_version=catalog.json["exams"][0]["version"]
        assert started.json["version"]==old_version
        exam_question=db.session.get(Question,"weighted-one")
        exam_question.question_text="Обновлённый текст"
        db.session.commit()
        text_version=http.get("/api/v1/desktop/catalog",headers=headers).json["exams"][0]["version"]
        assert text_version!=old_version
        db.session.add(QuestionOption(question_id="weighted-one",option_text="Вариант",position=0))
        db.session.commit()
        options_version=http.get("/api/v1/desktop/catalog",headers=headers).json["exams"][0]["version"]
        assert options_version!=text_version
        exam_question.points=2
        db.session.commit()
        points_version=http.get("/api/v1/desktop/catalog",headers=headers).json["exams"][0]["version"]
        assert points_version!=options_version
        assert http.post("/api/v1/exams/exam-weighted/start",headers=headers).json["version"]==points_version
        submitted=http.post("/api/v1/exams/submit",headers={**headers,"Idempotency-Key":"weighted-attempt"},
            json={"exam_id":started.json["id"],"answers":[
                {"question_id":"weighted-one","answer":"да"},
                {"question_id":"weighted-three","answer":"ошибка"}]})
        assert submitted.status_code==201
        assert submitted.json["score"]==50
        assert submitted.json["exam_points"]==25
        assert submitted.json["passed"] is False
        assert UserActivity.query.filter_by(user_id="student-id",event_type="exam").one().payload["grade"]==3
        other_topic_id=stable_id(TOPIC+"-practice")
        db.session.add(Topic(id=other_topic_id,subject_id=subject_id,name="Другая тема"))
        for index in range(13):
            qid=f"practice-{index}"
            db.session.add(Question(id=qid,topic_id=other_topic_id,question_text=qid,
                                    question_type="short_text",points=1,is_active=True))
            db.session.add(QuestionAnswerKey(question_id=qid,answer="практика"))
        db.session.commit()
        assert len(http.get("/api/v1/desktop/catalog",headers=headers).json["questions"])==13
        assert http.post("/api/v1/exams/start",json={"subject_id":subject_id},headers=headers).status_code==409
        db.session.remove();db.drop_all()

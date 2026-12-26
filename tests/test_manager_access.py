from types import SimpleNamespace

from tests.test_online_api import app, client
from server.app import routes
from server.app.extensions import db
from server.app.models import Profile


def test_manager_access(app, client, monkeypatch):
    app.extensions["supabase_jwks"] = SimpleNamespace(
        get_signing_key_from_jwt=lambda value: SimpleNamespace(key="test"))
    monkeypatch.setattr(routes.jwt, "decode", lambda token, *a, **kw: {"sub":token})
    monkeypatch.setattr(routes, "_confirmed_supabase_session", lambda *a: (True, None))
    monkeypatch.setattr(routes, "_supabase_auth_users", lambda: None)
    for role in ("admin","student","manager"):
        db.session.add(Profile(id=role,email=role+"@example.test",role=role))
    db.session.commit()

    def call(path, method="GET", role="manager", **kw):
        return client.open("/api/v1/"+path,method=method,
                           headers={"Authorization":"Bearer "+role},**kw)

    for path in ("users","users/student","audience","site-analytics","platform",
                 "achievements","xp","notifications","subjects","topics","content",
                 "assessment-page/exams","assessment-page/flashcards","exams",
                 "exams/candidates","flashcards"):
        response=call("admin/"+path)
        assert response.status_code==200,(path,response.status_code)
    for path in ("overview","assessment-page/questions","system-health","content/local-import","questions","content/question/q",
                 "audit","system-health","support/tickets","ai-analytics"):
        assert call("admin/"+path).status_code==403,path
    for method,path in (("PATCH","users/student"),("POST","users/student/delete-account"),
                        ("POST","achievements"),("POST","content/question/q")):
        assert call("admin/"+path,method,json={"role":"admin"}).status_code==403
    for path in ("content/lesson/demo","notifications","flashcards","exams","flashcards/image"):
        assert call("admin/"+path,"POST",json={}).status_code in (400,404,422),path
    assert call("admin/questions/image","POST").status_code==403
    for path in ("subjects","topics","support/tickets","questions","content/local-import"):
        assert call("admin/"+path,"POST",json={}).status_code in (403,405),path
    assert call("admin/users",role="student").status_code==403
    assert call("admin/users/student","PATCH","admin",json={"role":"manager"}).status_code==200
    assert call("me",role="student").get_json()["role"]=="manager"
    assert call("admin/users/student","PATCH","admin",json={"role":"user"}).status_code==200
    assert call("admin/users",role="student").status_code==403
    assert call("admin/overview",role="admin").status_code==200
    assert call("admin/users/manager","PATCH","admin",json={"is_active":False}).status_code==200
    assert call("admin/users").status_code==403

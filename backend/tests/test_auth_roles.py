"""Authentifizierung, CSRF, Rollen und Benutzerverwaltung."""

from tests.conftest import PASSWORD, Api


def test_login_logout_and_me(make_tenant, make_user):
    t = make_tenant("Kunde", "K1")
    make_user("u@k.example", t, "app_manager")
    api = Api(t.id)
    assert api.login("u@k.example", "falsch-falsch-falsch").status_code == 401
    r = api.login("U@K.example")  # E-Mail case-insensitiv
    assert r.status_code == 200
    me = api.get("/auth/me").json()
    assert me["memberships"][0]["role"] == "app_manager"
    assert api.post("/auth/logout").status_code == 204
    assert api.get("/auth/me").status_code == 401


def test_session_cookie_flags(make_tenant, make_user):
    make_user("u@k.example")
    r = Api().login("u@k.example")
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api" in cookie


def test_csrf_required_for_session_writes(make_tenant, login_as):
    t = make_tenant("Kunde", "K1")
    api = login_as("a@k.example", t)
    r = api.post("/applications", json={"name": "x", "vendor": "y"}, csrf=False)
    assert r.status_code == 403
    r = api.post("/applications", json={"name": "x", "vendor": "y"}, headers={"X-CSRF-Token": "falsch"}, csrf=False)
    assert r.status_code == 403
    assert api.post("/applications", json={"name": "x", "vendor": "y"}).status_code == 201


def test_account_lockout(make_user):
    make_user("lock@k.example")
    api = Api()
    for _ in range(5):
        assert api.login("lock@k.example", "falsch-falsch-falsch").status_code == 401
    assert api.login("lock@k.example").status_code == 423


def test_login_rate_limit(make_user):
    api = Api()
    codes = [api.login("nobody@k.example", "x" * 12).status_code for _ in range(12)]
    assert codes[-1] == 429


def test_must_change_password(make_tenant, login_as, db):
    t = make_tenant("Kunde", "K1")
    admin = login_as("admin@k.example", t)
    r = admin.post("/users", json={"email": "neu@k.example", "display_name": "Neu", "password": "Initial-Pass-123",
                                   "role": "app_manager"})
    assert r.status_code == 201
    neu = Api(t.id)
    assert neu.login("neu@k.example", "Initial-Pass-123").json()["must_change_password"] is True
    assert neu.get("/applications").status_code == 403
    assert neu.post("/auth/password", json={"current_password": "Initial-Pass-123",
                                            "new_password": "kurz"}).status_code == 422
    assert neu.post("/auth/password", json={"current_password": "Initial-Pass-123",
                                            "new_password": "Neues-Passwort-456"}).status_code == 204
    assert neu.get("/applications").status_code == 200


def test_read_only_sees_only_released(make_tenant, login_as, app_with_version):
    t = make_tenant("Kunde", "K1")
    admin = login_as("admin@k.example", t)
    app_rel, ver_rel = app_with_version(admin, name="Freigegeben")
    admin.post(f"/applications/{app_rel['id']}/versions", json={"version": "26.0", "status": "testing"})
    app_draft, ver_draft = app_with_version(admin, name="Entwurf", app_status="in_preparation")
    ro = login_as("ro@k.example", t, "read_only")

    assert [a["name"] for a in ro.get("/applications").json()["items"]] == ["Freigegeben"]
    assert ro.get(f"/applications/{app_draft['id']}").status_code == 404
    assert ro.get(f"/versions/{ver_draft['id']}").status_code == 404
    versions = [v["version"] for v in ro.get(f"/applications/{app_rel['id']}/versions").json()]
    assert versions == ["25.001"]
    assert ro.get("/dashboard").json()["application_count"] == 1


def test_read_only_cannot_write(make_tenant, login_as, app_with_version):
    t = make_tenant("Kunde", "K1")
    admin = login_as("admin@k.example", t)
    a, v = app_with_version(admin)
    ro = login_as("ro@k.example", t, "read_only")
    assert ro.post("/applications", json={"name": "x", "vendor": "y"}).status_code == 403
    assert ro.put(f"/versions/{v['id']}", json={"version": "1"}).status_code == 403
    assert ro.put(f"/versions/{v['id']}/packaging", json={}).status_code == 403
    assert ro.post(f"/applications/{a['id']}/issues", json={"title": "x", "is_cross_version": True}).status_code == 403
    assert ro.get("/users").status_code == 403


def test_app_manager_permissions(make_tenant, login_as, app_with_version):
    t = make_tenant("Kunde", "K1")
    login_as("admin@k.example", t)
    am = login_as("am@k.example", t, "app_manager")
    a, v = app_with_version(am, app_status="in_preparation")
    assert am.get(f"/applications/{a['id']}").status_code == 200  # Entwürfe sichtbar
    assert am.delete(f"/applications/{a['id']}").status_code == 403
    assert am.delete(f"/versions/{v['id']}").status_code == 403
    assert am.get("/users").status_code == 403
    assert am.get("/api-tokens").status_code == 403
    assert am.put("/settings", json={}).status_code == 403
    assert am.get("/tenants").status_code == 403


def test_tenant_admin_user_management(make_tenant, login_as, make_user):
    t1 = make_tenant("Kunde 1", "K1")
    t2 = make_tenant("Kunde 2", "K2")
    admin = login_as("admin@k1.example", t1)

    r = admin.post("/users", json={"email": "x@k1.example", "display_name": "X", "password": "Initial-Pass-123"})
    assert r.status_code == 201
    uid = r.json()["user_id"]
    assert admin.patch(f"/users/{uid}", json={"role": "app_manager"}).json()["role"] == "app_manager"
    assert admin.patch(f"/users/{uid}", json={"display_name": "Neu"}).json()["display_name"] == "Neu"

    # Benutzer, der auch Kunde 2 angehört: Kontodaten nicht änderbar (Kontoübernahme verhindern)
    shared = make_user("shared@example.com", t2, "tenant_admin")
    r = admin.post("/users", json={"email": "shared@example.com", "display_name": "S", "role": "read_only"})
    assert r.status_code == 201
    assert admin.patch(f"/users/{shared.id}", json={"password": "Uebernahme-Pass-1"}).status_code == 403
    assert admin.patch(f"/users/{shared.id}", json={"is_active": False}).status_code == 403
    assert admin.patch(f"/users/{shared.id}", json={"role": "app_manager"}).status_code == 200

    # Letzter Tenant Admin kann sich nicht selbst entfernen/herabstufen
    me = admin.get("/auth/me").json()["id"]
    assert admin.patch(f"/users/{me}", json={"role": "read_only"}).status_code == 409
    assert admin.delete(f"/users/{me}").status_code == 409


def test_platform_admin(make_tenant, login_as):
    t = make_tenant("Kunde", "K1")
    tenant_admin = login_as("ta@k.example", t)
    assert tenant_admin.post("/tenants", json={"name": "X", "customer_code": "X1"}).status_code == 403
    assert tenant_admin.get("/admin/users").status_code == 403
    assert tenant_admin.get("/admin/overview").status_code == 403

    pa = login_as("pa@example.com", platform_admin=True)
    r = pa.post("/tenants", json={"name": "Neu GmbH", "customer_code": "NEU-01", "contact_email": "IT@neu.example"})
    assert r.status_code == 201
    new_id = r.json()["id"]
    assert pa.post("/tenants", json={"name": "Dup", "customer_code": "neu-01"}).status_code == 409
    # Platform Admin kann jeden Mandanten betreten
    assert pa.get("/applications", tenant=new_id).status_code == 200
    r = pa.post("/admin/users", json={"email": "first@neu.example", "display_name": "First", "password": PASSWORD})
    uid = r.json()["id"]
    r = pa.put(f"/admin/users/{uid}/memberships", json={"tenant_id": new_id, "role": "tenant_admin"})
    assert r.json()["memberships"][0]["role"] == "tenant_admin"
    ov = {o["customer_code"]: o for o in pa.get("/admin/overview").json()}
    assert ov["NEU-01"]["user_count"] == 1
    # Löschen nur inaktiver Mandanten
    assert pa.delete(f"/tenants/{new_id}").status_code == 409
    pa.patch(f"/tenants/{new_id}", json={"status": "inactive"})
    assert pa.delete(f"/tenants/{new_id}").status_code == 204


def test_inactive_tenant_blocks_members(make_tenant, login_as, db):
    t = make_tenant("Kunde", "K1")
    api = login_as("u@k.example", t)
    t.status = "inactive"
    db.commit()
    assert api.get("/applications").status_code == 404


def test_api_token_lifecycle(make_tenant, login_as):
    t = make_tenant("Kunde", "K1")
    admin = login_as("admin@k.example", t)
    assert admin.post("/api-tokens", json={"name": "x", "role": "tenant_admin"}).status_code == 422
    created = admin.post("/api-tokens", json={"name": "ansible", "role": "read_only"}).json()
    bot = Api(token=created["token"])
    assert bot.get("/applications").status_code == 200
    assert bot.post("/applications", json={"name": "x", "vendor": "y"}).status_code == 403
    assert bot.get("/auth/me").status_code == 403
    assert "token" not in admin.get("/api-tokens").json()[0]
    assert admin.delete(f"/api-tokens/{created['id']}").status_code == 204
    assert bot.get("/applications").status_code == 401
    assert Api(token="ar_xxx_invalid").get("/applications").status_code == 401


def test_audit_log(make_tenant, login_as):
    t = make_tenant("Kunde", "K1")
    admin = login_as("admin@k.example", t)
    admin.post("/api-tokens", json={"name": "ansible"})
    actions = [e["action"] for e in admin.get("/audit").json()]
    assert "api_token.create" in actions

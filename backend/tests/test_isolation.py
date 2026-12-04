"""Mandantentrennung: Kunde A darf Daten von Kunde B weder sehen noch verändern."""

import pytest

from tests.conftest import Api


@pytest.fixture
def b_data(two_tenants, app_with_version):
    a, b, api_a, api_b = two_tenants
    app_b, ver_b = app_with_version(api_b, name="Geheim-App B")
    src = api_b.post(f"/versions/{ver_b['id']}/sources", json={
        "label": "Ablage", "source_type": "smb", "location": r"\\fs-b\software\reader"}).json()
    issue = api_b.post(f"/applications/{app_b['id']}/issues", json={
        "title": "Absturz B", "version_id": ver_b["id"]}).json()
    doc = api_b.post(f"/applications/{app_b['id']}/documents", json={"title": "Doku B", "content": "x"}).json()
    dep = api_b.post(f"/versions/{ver_b['id']}/dependencies", json={"external_name": "VC++ 2022"}).json()
    return {"a": a, "b": b, "api_a": api_a, "api_b": api_b, "app": app_b, "ver": ver_b,
            "src": src, "issue": issue, "doc": doc, "dep": dep}


def test_list_and_search_do_not_leak(b_data, app_with_version):
    api_a: Api = b_data["api_a"]
    app_with_version(api_a, name="Eigene App A")
    names = [i["name"] for i in api_a.get("/applications").json()["items"]]
    assert names == ["Eigene App A"]
    assert api_a.get("/versions").json()["total"] == 1
    assert api_a.get("/issues").json()["total"] == 0
    hits = api_a.get("/search", params={"q": "Geheim"}).json()["hits"]
    assert hits == []
    dash = api_a.get("/dashboard").json()
    assert dash["application_count"] == 1
    cat = api_a.get("/automation/catalog").json()
    assert [x["name"] for x in cat["applications"]] == ["Eigene App A"]


@pytest.mark.parametrize("method,url", [
    ("GET", "/applications/{app}"),
    ("PUT", "/applications/{app}"),
    ("DELETE", "/applications/{app}"),
    ("GET", "/applications/{app}/versions"),
    ("POST", "/applications/{app}/versions"),
    ("GET", "/applications/{app}/issues"),
    ("POST", "/applications/{app}/issues"),
    ("GET", "/applications/{app}/documents"),
    ("GET", "/applications/{app}/changelog"),
    ("GET", "/versions/{ver}"),
    ("PUT", "/versions/{ver}"),
    ("DELETE", "/versions/{ver}"),
    ("GET", "/versions/{ver}/packaging"),
    ("PUT", "/versions/{ver}/packaging"),
    ("GET", "/versions/{ver}/sources"),
    ("POST", "/versions/{ver}/sources"),
    ("GET", "/versions/{ver}/issues"),
    ("GET", "/versions/{ver}/guide"),
    ("PUT", "/versions/{ver}/guide/installation"),
    ("GET", "/versions/{ver}/dependencies"),
    ("GET", "/sources/{src}"),
    ("PUT", "/sources/{src}"),
    ("DELETE", "/sources/{src}"),
    ("GET", "/issues/{issue}"),
    ("PUT", "/issues/{issue}"),
    ("DELETE", "/issues/{issue}"),
    ("GET", "/documents/{doc}"),
    ("PUT", "/documents/{doc}"),
    ("DELETE", "/documents/{doc}"),
    ("PUT", "/dependencies/{dep}"),
    ("DELETE", "/dependencies/{dep}"),
    ("GET", "/automation/versions/{ver}"),
])
def test_foreign_ids_return_404(b_data, method, url):
    """ID-Manipulation: fremde IDs verhalten sich wie nicht existierende (404, kein 403)."""
    api_a: Api = b_data["api_a"]
    path = url.format(app=b_data["app"]["id"], ver=b_data["ver"]["id"], src=b_data["src"]["id"],
                      issue=b_data["issue"]["id"], doc=b_data["doc"]["id"], dep=b_data["dep"]["id"])
    bodies = {
        "/applications/{app}": {"name": "x", "vendor": "y"},
        "/applications/{app}/versions": {"version": "1"},
        "/applications/{app}/issues": {"title": "x", "is_cross_version": True},
        "/versions/{ver}": {"version": "1"},
        "/versions/{ver}/packaging": {},
        "/versions/{ver}/sources": {"label": "x", "source_type": "other_url", "location": "https://x.example"},
        "/versions/{ver}/guide/installation": {"content": "x"},
        "/sources/{src}": {"label": "x", "source_type": "other_url", "location": "https://x.example"},
        "/issues/{issue}": {"title": "x", "is_cross_version": True},
        "/documents/{doc}": {"title": "x"},
        "/dependencies/{dep}": {"external_name": "x"},
    }
    r = api_a.request(method, path, json=bodies.get(url) if method in ("POST", "PUT") else None)
    assert r.status_code == 404, (r.status_code, r.text)

    # Daten von B sind unverändert vorhanden
    api_b: Api = b_data["api_b"]
    assert api_b.get(f"/applications/{b_data['app']['id']}").status_code == 200
    assert api_b.get(f"/sources/{b_data['src']['id']}").status_code == 200
    assert api_b.get(f"/issues/{b_data['issue']['id']}").json()["title"] == "Absturz B"


def test_tenant_header_manipulation(b_data):
    api_a: Api = b_data["api_a"]
    r = api_a.get("/applications", tenant=b_data["b"].id)
    assert r.status_code == 404
    r = api_a.get("/applications", tenant="kein-uuid")
    assert r.status_code == 404
    r = api_a.get("/applications", headers={}, tenant=None)
    api_a.tenant_id = None
    assert api_a.get("/applications").status_code == 400


def test_cross_tenant_references_rejected(b_data, app_with_version, make_user):
    api_a: Api = b_data["api_a"]
    app_a, ver_a = app_with_version(api_a, name="App A")
    # Abhängigkeit auf App eines anderen Mandanten
    r = api_a.post(f"/versions/{ver_a['id']}/dependencies",
                   json={"depends_on_application_id": b_data["app"]["id"]})
    assert r.status_code == 404
    # Owner aus anderem Mandanten
    user_b = make_user("user@b.example", b_data["b"], "read_only")
    r = api_a.put(f"/applications/{app_a['id']}", json={"name": "App A", "vendor": "Adobe",
                                                       "owner_user_id": str(user_b.id)})
    assert r.status_code == 422
    # Problem mit Version eines anderen Mandanten
    r = api_a.post(f"/applications/{app_a['id']}/issues", json={"title": "x", "version_id": b_data["ver"]["id"]})
    assert r.status_code == 404
    # Klonen aus fremder Version
    r = api_a.post(f"/applications/{app_a['id']}/versions",
                   json={"version": "2.0", "clone_from_version_id": b_data["ver"]["id"]})
    assert r.status_code == 404


def test_tenant_id_in_body_is_rejected(two_tenants):
    a, b, api_a, _ = two_tenants
    r = api_a.post("/applications", json={"name": "x", "vendor": "y", "tenant_id": str(b.id)})
    assert r.status_code == 422


def test_user_management_isolated(b_data, make_user):
    api_a: Api = b_data["api_a"]
    user_b = make_user("someone@b.example", b_data["b"], "read_only")
    assert all(u["email"] != "someone@b.example" for u in api_a.get("/users").json())
    assert api_a.patch(f"/users/{user_b.id}", json={"role": "tenant_admin"}).status_code == 404
    assert api_a.patch(f"/users/{user_b.id}", json={"password": "Neues-Passwort-999"}).status_code == 404
    assert api_a.delete(f"/users/{user_b.id}").status_code == 404


def test_api_token_bound_to_tenant(b_data, app_with_version):
    api_a: Api = b_data["api_a"]
    app_with_version(api_a, name="App A")
    token = api_a.post("/api-tokens", json={"name": "ansible", "role": "read_only"}).json()["token"]
    bot = Api(token=token)
    items = bot.get("/applications").json()["items"]
    assert [i["name"] for i in items] == ["App A"]
    assert bot.get("/applications", tenant=b_data["b"].id).status_code == 403
    assert bot.get(f"/applications/{b_data['app']['id']}").status_code == 404
    assert bot.get(f"/automation/versions/{b_data['ver']['id']}").status_code == 404

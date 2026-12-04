"""Fachlogik: Applikationen, Versionen, Paketierung, Probleme, Quellen, Suche, Export."""

import pytest
import yaml

from tests.conftest import APP_PAYLOAD, Api


@pytest.fixture
def admin(make_tenant, login_as) -> Api:
    return login_as("admin@k.example", make_tenant("Kunde", "K1"))


def test_application_crud_and_changelog(admin):
    r = admin.post("/applications", json=APP_PAYLOAD)
    assert r.status_code == 201
    a = r.json()
    assert a["tags"] == ["office", "pdf"]
    assert admin.post("/applications", json={**APP_PAYLOAD, "name": "reader dc"}).status_code == 409

    upd = {**APP_PAYLOAD, "category": "PDF-Tools", "tags": ["pdf"]}
    r = admin.put(f"/applications/{a['id']}", json=upd)
    assert r.json()["category"] == "PDF-Tools" and r.json()["tags"] == ["pdf"]

    log = admin.get(f"/applications/{a['id']}/changelog").json()
    assert [e["action"] for e in log] == ["update", "create"]
    assert log[0]["changes"]["category"] == ["Office", "PDF-Tools"]
    assert log[0]["changes"]["tags"] == [["office", "pdf"], ["pdf"]]
    assert log[0]["user"]["email"] == "admin@k.example"

    assert admin.delete(f"/applications/{a['id']}").status_code == 204
    assert admin.get(f"/applications/{a['id']}").status_code == 404


def test_url_validation(admin):
    bad = [
        {"vendor_website": "https://user:pass@adobe.com"},
        {"vendor_website": "javascript:alert(1)"},
        {"internal_download_path": "https://files.example/app.exe?sig=abc"},
    ]
    for extra in bad:
        r = admin.post("/applications", json={**APP_PAYLOAD, **extra})
        assert r.status_code == 422, extra
    ok = admin.post("/applications", json={**APP_PAYLOAD, "internal_download_path": r"\\fs01\software\adobe"})
    assert ok.status_code == 201


def test_list_filters_and_owner(admin, app_with_version):
    me = admin.get("/auth/me").json()["id"]
    a1, _ = app_with_version(admin, name="Alpha")
    app_with_version(admin, name="Beta", version="1.0")
    admin.put(f"/applications/{a1['id']}", json={**APP_PAYLOAD, "name": "Alpha", "owner_user_id": me,
                                                "platform": "multi"})
    r = admin.get("/applications", params={"platform": "multi"}).json()
    assert [i["name"] for i in r["items"]] == ["Alpha"] and r["items"][0]["owner"]["id"] == me
    assert admin.get("/applications", params={"without_owner": True}).json()["total"] == 1
    assert admin.get("/applications", params={"version": "1.0"}).json()["items"][0]["name"] == "Beta"
    assert admin.get("/applications", params={"q": "pdf"}).json()["total"] == 2  # Tag-Suche
    assert admin.get("/applications", params={"q": "100%_"}).json()["total"] == 0  # Wildcards escaped
    facets = admin.get("/applications/facets").json()
    assert facets["vendors"] == ["Adobe"] and "pdf" in facets["tags"]


def test_versions_sorting_clone_and_packaging(admin, app_with_version):
    a, v1 = app_with_version(admin, version="24.002")
    for ver in ("25.10", "25.001", "25.002"):
        assert admin.post(f"/applications/{a['id']}/versions", json={"version": ver}).status_code == 201
    versions = [v["version"] for v in admin.get(f"/applications/{a['id']}/versions").json()]
    assert versions == ["25.10", "25.002", "25.001", "24.002"]
    assert admin.post(f"/applications/{a['id']}/versions", json={"version": "24.002"}).status_code == 409

    pk = {
        "packaging_method": "psadt",
        "psadt_version": "4.1.0",
        "package_install_command": "Invoke-AppDeployToolkit.exe -DeploymentType Install -DeployMode Silent",
        "detection_method": "msi_product_code",
        "detection_rules": [{"type": "msi", "product_code": "{AC76BA86-7AD7-1031-7B44-AC0F074E4100}",
                             "product_version": "24.002", "operator": "greater_equal"}],
        "requirements": {"os_min_version": "10.0.19045", "architectures": ["x64"], "min_disk_space_mb": 1024},
        "mecm_deployment_type": "script",
        "mecm_install_behavior": "system",
        "intune_install_context": "system",
        "intune_restart_behavior": "based_on_return_code",
        "intune_assignment_profiles": ["Alle Clients"],
    }
    r = admin.put(f"/versions/{v1['id']}/packaging", json=pk)
    assert r.status_code == 200, r.text
    assert r.json()["detection_rules"][0]["product_code"].startswith("{AC76")
    bad = {**pk, "detection_rules": [{"type": "msi", "product_code": "keine-guid"}]}
    assert admin.put(f"/versions/{v1['id']}/packaging", json=bad).status_code == 422
    bad = {**pk, "detection_rules": [{"type": "unbekannt"}]}
    assert admin.put(f"/versions/{v1['id']}/packaging", json=bad).status_code == 422

    admin.put(f"/versions/{v1['id']}/guide/installation", json={"content": "Setup starten"})
    admin.post(f"/versions/{v1['id']}/sources", json={"label": "Hersteller", "source_type": "vendor_download",
                                                      "location": "https://get.adobe.com/reader"})
    # Neue Version aus Vorlage
    r = admin.post(f"/applications/{a['id']}/versions",
                   json={"version": "26.001", "clone_from_version_id": v1["id"]})
    assert r.status_code == 201
    v2 = r.json()
    assert v2["install_command"] == v1["install_command"]
    assert v2["exit_codes"] == v1["exit_codes"]
    assert admin.get(f"/versions/{v2['id']}/packaging").json()["psadt_version"] == "4.1.0"
    guide = {s["kind"]: s["content"] for s in admin.get(f"/versions/{v2['id']}/guide").json()}
    assert guide["installation"] == "Setup starten" and guide["validation"] == ""
    assert len(admin.get(f"/versions/{v2['id']}/sources").json()) == 1


def test_exit_codes_validation(admin, app_with_version):
    a, v = app_with_version(admin)
    body = {"version": "25.001", "exit_codes": [{"code": 0, "type": "success"}, {"code": 0, "type": "failure"}]}
    assert admin.put(f"/versions/{v['id']}", json=body).status_code == 422
    body["exit_codes"][1] = {"code": 1641, "type": "hard_reboot"}
    assert admin.put(f"/versions/{v['id']}", json=body).status_code == 200


def test_sources_validation(admin, app_with_version):
    _, v = app_with_version(admin)
    url = f"/versions/{v['id']}/sources"
    cases = [
        ({"source_type": "smb", "location": "https://x.example/a"}, 422),
        ({"source_type": "smb", "location": r"\\fileserver\pakete\adobe"}, 201),
        ({"source_type": "azure_blob", "location": "https://acc.blob.core.windows.net/c/a.exe?sv=1&sig=SECRET"}, 422),
        ({"source_type": "azure_blob", "location": "https://acc.blob.core.windows.net/c/a.exe"}, 201),
        ({"source_type": "internal_https", "location": "http://intern.example/a.exe"}, 422),
        ({"source_type": "sharepoint", "location": "https://admin:pw@contoso.sharepoint.com/x"}, 422),
        ({"source_type": "other_url", "location": "https://x.example", "sha256": "abc"}, 422),
        ({"source_type": "other_url", "location": "https://x.example", "sha256": "A" * 64}, 201),
    ]
    for body, expected in cases:
        r = admin.post(url, json={"label": "Q", **body})
        assert r.status_code == expected, (body, r.text)
    assert all(s["sha256"] in (None, "a" * 64) for s in admin.get(url).json())


def test_issues_cross_version_and_persistence(admin, app_with_version):
    a, v1 = app_with_version(admin, version="1.0")
    v2 = admin.post(f"/applications/{a['id']}/versions", json={"version": "2.0"}).json()
    admin.post(f"/applications/{a['id']}/issues", json={"title": "Nur 1.0", "version_id": v1["id"]})
    admin.post(f"/applications/{a['id']}/issues", json={"title": "Immer", "is_cross_version": True,
                                                        "status": "workaround", "workaround": "Neustart"})
    assert admin.post(f"/applications/{a['id']}/issues", json={"title": "ohne"}).status_code == 422

    assert {i["title"] for i in admin.get(f"/versions/{v1['id']}/issues").json()} == {"Nur 1.0", "Immer"}
    assert {i["title"] for i in admin.get(f"/versions/{v2['id']}/issues").json()} == {"Immer"}
    # Version löschen: Problem bleibt an der Applikation erhalten
    admin.delete(f"/versions/{v1['id']}")
    issues = admin.get(f"/applications/{a['id']}/issues").json()
    assert {i["title"] for i in issues} == {"Nur 1.0", "Immer"}
    assert next(i for i in issues if i["title"] == "Nur 1.0")["version_id"] is None


def test_dependencies(admin, app_with_version):
    a, v = app_with_version(admin, name="App")
    runtime, _ = app_with_version(admin, name="Runtime")
    r = admin.post(f"/versions/{v['id']}/dependencies", json={"depends_on_application_id": runtime["id"],
                                                             "min_version": "14.0"})
    assert r.status_code == 201 and r.json()["depends_on_application_name"] == "Adobe Runtime"
    assert admin.post(f"/versions/{v['id']}/dependencies",
                      json={"depends_on_application_id": a["id"]}).status_code == 422
    assert admin.post(f"/versions/{v['id']}/dependencies",
                      json={"external_name": "x", "depends_on_application_id": runtime["id"]}).status_code == 422


def test_documents(admin, app_with_version):
    a, v = app_with_version(admin)
    r = admin.post(f"/applications/{a['id']}/documents", json={"title": "Lizenzierung", "content": "# Hinweis"})
    assert r.status_code == 201
    assert admin.post(f"/applications/{a['id']}/documents", json={"title": "x", "kind": "installation"}).status_code == 422
    assert len(admin.get(f"/applications/{a['id']}/documents").json()) == 1
    assert len(admin.get(f"/versions/{v['id']}/guide").json()) == 6


def test_search_in_technical_documentation(admin, app_with_version):
    a, v = app_with_version(admin)
    admin.put(f"/versions/{v['id']}/packaging", json={
        "install_script": "Start-ADTMsiProcess -Action Install -FilePath 'AcroRead.msi'",
        "detection_method": "registry",
        "detection_rules": [{"type": "registry", "key": "SOFTWARE\\Adobe\\Acrobat Reader\\DC", "value_name": "Ver"}],
    })
    admin.post(f"/applications/{a['id']}/issues", json={"title": "Fehler 1603", "is_cross_version": True,
                                                        "error_message": "MSI error 1603 fatal"})
    admin.put(f"/versions/{v['id']}/guide/validation", json={"content": "Prüfe Eintrag in Programme und Features"})

    def types(q):
        return {h["type"] for h in admin.get("/search", params={"q": q}).json()["hits"]}

    assert "version" in types("EULA_ACCEPT")  # Installationsparameter
    assert "packaging" in types("Start-ADTMsiProcess")  # Skript
    assert "packaging" in types("Acrobat Reader\\DC")  # Detection Rule (JSON)
    assert "issue" in types("1603")
    assert "document" in types("Programme und Features")
    assert "application" in types("adobe")


def test_dashboard(admin, app_with_version):
    a, v = app_with_version(admin)
    app_with_version(admin, name="Ohne Release", version_status="testing")
    admin.put(f"/versions/{v['id']}", json={**{"version": "25.001", "status": "released",
                                              "end_of_support_date": "2020-01-01"}})
    admin.post(f"/applications/{a['id']}/issues", json={"title": "x", "is_cross_version": True})
    d = admin.get("/dashboard").json()
    assert d["application_count"] == 2 and d["version_count"] == 2
    assert d["without_owner"]["count"] == 2
    assert [x["name"] for x in d["without_current_version"]["items"]] == ["Ohne Release"]
    assert [x["name"] for x in d["with_open_issues"]["items"]] == ["Reader DC"]
    assert [x["version"] for x in d["expiring_versions"]["items"]] == ["25.001"]
    assert [x["name"] for x in d["without_install_docs"]["items"]] == ["Reader DC"]  # install_command entfernt


def test_ansible_export(admin, app_with_version):
    a, v = app_with_version(admin)
    admin.put(f"/versions/{v['id']}/packaging", json={"detection_method": "registry",
                                                     "install_script": "Zeile 1\nZeile 2"})
    data = admin.get(f"/automation/versions/{v['id']}").json()
    assert data["schema_version"] == 1
    app = data["application"]
    assert app["name"] == "Reader DC" and app["version"] == "25.001"
    assert app["install_command"].startswith("setup.exe")
    assert app["detection_method"] == "registry"
    assert app["exit_codes"][1]["code"] == 3010

    r = admin.get(f"/automation/versions/{v['id']}", params={"format": "yaml"})
    assert r.headers["content-type"].startswith("application/yaml")
    parsed = yaml.safe_load(r.text)
    assert parsed["application"]["packaging"]["install_script"] == "Zeile 1\nZeile 2"

    admin.post(f"/applications/{a['id']}/versions", json={"version": "26.0", "status": "testing"})
    cat = admin.get("/automation/catalog").json()["applications"]
    assert [x["version"] for x in cat] == ["25.001"]
    cat = admin.get("/automation/catalog", params={"status": ["released", "testing"]}).json()["applications"]
    assert len(cat) == 2


def test_settings(admin):
    s = admin.get("/settings").json()
    assert s["eos_warning_days"] == 90
    s["categories"] = ["Office", "Browser"]
    assert admin.put("/settings", json=s).json()["categories"] == ["Office", "Browser"]
    assert admin.put("/settings", json={**s, "unknown": 1}).status_code == 422

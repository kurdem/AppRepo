"""Test-Setup: echte PostgreSQL-Datenbank, Schema via Alembic, Daten pro Test geleert."""

import os

os.environ.setdefault("APPREPO_ENVIRONMENT", "test")
os.environ.setdefault(
    "APPREPO_DATABASE_URL", "postgresql+psycopg://apprepo:apprepo@localhost:5432/apprepo_test"
)
os.environ.setdefault("APPREPO_COOKIE_SECURE", "false")
os.environ.setdefault("APPREPO_SECRET_KEY", "test-secret-key-test-secret-key-0123456789")

import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from alembic import command  # noqa: E402
from app.api.v1.auth import login_limiter  # noqa: E402
from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, Tenant, TenantUser, User  # noqa: E402

PASSWORD = "Sicheres-Passwort-123"
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    login_limiter.reset()
    yield
    with engine.begin() as conn:
        tables = [r[0] for r in conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' "
            "AND tablename NOT IN ('roles','alembic_version')"))]
        conn.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


class Api:
    """Testclient je Benutzer: eigene Cookies, CSRF-Header und aktiver Mandant."""

    def __init__(self, tenant_id: uuid.UUID | str | None = None, token: str | None = None):
        self.client = TestClient(app)
        self.csrf: str | None = None
        self.tenant_id = str(tenant_id) if tenant_id else None
        self.token = token

    def login(self, email: str, password: str = PASSWORD):
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            self.csrf = r.json()["csrf_token"]
        return r

    def request(self, method: str, url: str, *, tenant: str | uuid.UUID | None = None, csrf: bool = True,
                headers: dict | None = None, **kw):
        h = dict(headers or {})
        t = tenant or self.tenant_id
        if t:
            h["X-Tenant-ID"] = str(t)
        if csrf and self.csrf:
            h["X-CSRF-Token"] = self.csrf
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return self.client.request(method, f"/api/v1{url}", headers=h, **kw)

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def put(self, url, **kw):
        return self.request("PUT", url, **kw)

    def patch(self, url, **kw):
        return self.request("PATCH", url, **kw)

    def delete(self, url, **kw):
        return self.request("DELETE", url, **kw)


@pytest.fixture
def make_tenant(db):
    def _make(name: str, code: str | None = None) -> Tenant:
        t = Tenant(name=name, customer_code=code or name.upper().replace(" ", "")[:20], settings={})
        db.add(t)
        db.commit()
        return t

    return _make


@pytest.fixture
def make_user(db):
    def _make(email: str, tenant: Tenant | None = None, role: str = "tenant_admin",
              platform_admin: bool = False) -> User:
        u = User(email=email, display_name=email.split("@")[0], password_hash=hash_password(PASSWORD),
                 is_platform_admin=platform_admin)
        db.add(u)
        db.flush()
        if tenant is not None:
            r = db.scalar(select(Role).where(Role.code == role))
            db.add(TenantUser(tenant_id=tenant.id, user_id=u.id, role_id=r.id))
        db.commit()
        return u

    return _make


@pytest.fixture
def login_as(make_user):
    def _login(email: str, tenant: Tenant | None = None, role: str = "tenant_admin",
               platform_admin: bool = False) -> Api:
        make_user(email, tenant, role, platform_admin)
        api = Api(tenant.id if tenant else None)
        assert api.login(email).status_code == 200
        return api

    return _login


@pytest.fixture
def two_tenants(make_tenant, login_as):
    """Zwei Mandanten mit je einem Tenant Admin."""
    a = make_tenant("Kunde A", "KUNDE-A")
    b = make_tenant("Kunde B", "KUNDE-B")
    return a, b, login_as("admin@a.example", a), login_as("admin@b.example", b)


APP_PAYLOAD = {
    "name": "Reader DC",
    "vendor": "Adobe",
    "category": "Office",
    "platform": "windows",
    "architecture": "x64",
    "status": "released",
    "tags": ["PDF", "office"],
    "vendor_website": "https://www.adobe.com",
}

VERSION_PAYLOAD = {
    "version": "25.001",
    "status": "released",
    "installer_type": "exe",
    "installer_file_name": "AcroRdrDC2500120000_de_DE.exe",
    "install_command": 'setup.exe /sAll /rs /msi EULA_ACCEPT=YES',
    "uninstall_command": "msiexec /x {AC76BA86-7AD7-1031-7B44-AC0F074E4100} /qn",
    "reboot_behavior": "may_require",
    "exit_codes": [{"code": 0, "type": "success"}, {"code": 3010, "type": "soft_reboot"}],
}


@pytest.fixture
def app_with_version():
    def _make(api: Api, name: str = "Reader DC", version: str = "25.001", app_status: str = "released",
              version_status: str = "released") -> tuple[dict, dict]:
        r = api.post("/applications", json={**APP_PAYLOAD, "name": name, "status": app_status})
        assert r.status_code == 201, r.text
        a = r.json()
        r = api.post(f"/applications/{a['id']}/versions",
                     json={**VERSION_PAYLOAD, "version": version, "status": version_status})
        assert r.status_code == 201, r.text
        return a, r.json()

    return _make

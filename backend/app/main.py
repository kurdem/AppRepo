"""FastAPI-Anwendung: Router-Registrierung, Security-Header, Healthchecks."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import applications, auth, content, dashboard, tenants, tokens, users, versions
from app.core.db import SessionLocal
from app.integrations.ansible import router as ansible
from app.services.bootstrap import ensure_bootstrap_admin, ensure_roles

logging.basicConfig(level=logging.INFO)

API_PREFIX = "/api/v1"
BOOTSTRAP_LOCK_KEY = 0x41505052  # "APPR"


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        # Mehrere Worker starten parallel: Advisory Lock serialisiert die Initialisierung.
        db.execute(text("SELECT pg_advisory_lock(:k)"), {"k": BOOTSTRAP_LOCK_KEY})
        try:
            ensure_roles(db)
            ensure_bootstrap_admin(db)
        finally:
            db.rollback()
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": BOOTSTRAP_LOCK_KEY})
            db.commit()
    yield


app = FastAPI(
    title="AppRepo API",
    version="1.0.0",
    description=(
        "Multi-Tenant Application Packaging Repository.\n\n"
        "**Authentifizierung**: Browser-Session (Cookie + `X-CSRF-Token`) oder "
        "`Authorization: Bearer <API-Token>`.\n\n"
        "**Mandant**: Bei Sessions per Header `X-Tenant-ID`; API-Tokens sind fest an einen Mandanten gebunden."
    ),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/v1/openapi.json",
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


for r in (auth.router, tenants.router, users.router, tokens.router, applications.router, versions.router,
          content.router, dashboard.router, ansible.router):
    app.include_router(r, prefix=API_PREFIX)


@app.get("/api/health", tags=["System"])
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/health/ready", tags=["System"])
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}

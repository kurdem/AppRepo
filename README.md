# AppRepo – Multi-Tenant Application Packaging Repository

Webbasiertes Repository für Softwarepakete und Paketierungsdaten (PSADT, MECM, Intune) mit
strikter Mandantentrennung. Phase 1 (MVP) liefert die Weboberfläche und eine REST-API; die
Ansible-Automatisierung (Phase 2) ist architektonisch vorbereitet (`/api/v1/automation`).

| Bereich | Inhalt |
|---|---|
| Mandanten | Verwaltung durch Platform Administratoren, serverseitige Isolation jeder Abfrage |
| Rollen | Platform Administrator, Tenant Administrator, Application Manager, Read Only |
| Applikationen / Versionen | strikt getrennt; Installations-, Deinstallations-, Reparaturbefehle, Exitcodes |
| Paketierung | PSADT, Detection Rules, Requirements, Dependencies, MECM- und Intune-Parameter |
| Dokumentation | Installationsanleitung je Version (Markdown), weitere Dokumente |
| Probleme | Ursache, Workaround, Lösung, versionsübergreifend markierbar |
| Quellen | Download-/Ablageorte (keine Binärdateien, keine Zugangsdaten in URLs), SHA256 |
| Suche | über Applikationen, Versionen, Befehle, Skripte, Detection Rules, Probleme, Doku |
| API | REST `/api/v1`, OpenAPI unter `/api/docs`, API-Tokens je Mandant |

Dokumentation:

- [ARCHITECTURE.md](ARCHITECTURE.md) – Analyse, Annahmen, Architektur, Datenmodell, Sicherheit, Phase 2
- [docs/OPERATIONS.md](docs/OPERATIONS.md) – Installation, TLS, Backup/Restore, Update, Betrieb
- [docs/API.md](docs/API.md) – Authentifizierung, Endpunkte, Ansible-Export
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) – Umsetzungsplan und Status

## Schnellstart (Docker Compose, Ubuntu)

Voraussetzung: Docker Engine ≥ 24 mit Compose-Plugin.

```bash
git clone <repo-url> apprepo && cd apprepo
cp .env.example .env
# Pflicht: POSTGRES_PASSWORD, APPREPO_BOOTSTRAP_ADMIN_EMAIL, APPREPO_BOOTSTRAP_ADMIN_PASSWORD
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" .env
nano .env

docker compose up -d --build --wait
docker compose ps
```

Die Oberfläche lauscht standardmäßig auf `http://127.0.0.1:8080` und ist für den Betrieb hinter
einem TLS-Reverse-Proxy gedacht (siehe [docs/OPERATIONS.md](docs/OPERATIONS.md#tls--reverse-proxy)).

> Session-Cookies sind standardmäßig `Secure` und werden vom Browser nur über HTTPS gesendet.
> Für einen ersten Test ohne TLS `APPREPO_COOKIE_SECURE=false` setzen – nie in Produktion.

Erster Login: mit `APPREPO_BOOTSTRAP_ADMIN_EMAIL` / `..._PASSWORD`. Das Passwort muss sofort
geändert werden. Danach die beiden Werte in `.env` wieder leeren. Anschließend unter
„Mandanten“ den ersten Mandanten anlegen und Benutzer zuordnen.

### Demo-Daten (optional, nur Test)

```bash
docker compose exec backend python -m app.cli seed-demo
```

Legt zwei Mandanten (`DEMO-A`, `DEMO-B`) mit Beispiel-Applikationen an. Alle Demo-Konten nutzen
das Passwort `Demo-Passwort-2026`:

| Konto | Rolle |
|---|---|
| `platform@demo.local` | Platform Administrator |
| `admin@demo-a.local`, `admin@demo-b.local` | Tenant Administrator |
| `paketierer@demo-a.local`, `paketierer@demo-b.local` | Application Manager |
| `leser@demo-a.local`, `leser@demo-b.local` | Read Only |

### Admin-Zugang zurücksetzen

```bash
docker compose exec backend python -m app.cli create-admin --email admin@example.org
# fragt das Passwort interaktiv ab; ein bestehendes Konto wird reaktiviert und entsperrt
```

## Technik

| Schicht | Technologie |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, Argon2id |
| Datenbank | PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Mantine 8, TanStack Query |
| Auslieferung | nginx (statische Dateien, API-Proxy, Rate Limit, CSP), Docker Compose |

## Projektstruktur

```
backend/
  app/
    api/v1/            REST-Router (auth, tenants, users, tokens, applications, versions, content, dashboard)
    auth/              Principal, Session/Token-Auflösung
    tenancy/           TenantContext: mandantengefilterte Abfragen, Rollen → Berechtigungen
    models/            SQLAlchemy-Modelle
    schemas/           Pydantic Ein-/Ausgabeschemas (Validierung)
    services/          Audit/Änderungsverlauf, Validierung, Bootstrap
    integrations/      ansible/ – stabiles Exportformat (Schema v1) für Phase 2
    cli.py             create-admin, seed-demo
  alembic/             Datenbankmigrationen
  tests/               pytest (Isolation, Rollen, Fachlogik)
frontend/
  src/pages/           Seiten
  src/components/      Layout, Applikations-Tabs, gemeinsame Komponenten
  nginx.conf           Produktions-Webserver
automation/ansible/    Beispiel-Playbooks für die API
docs/                  Betrieb, API, Umsetzungsplan
docker-compose.yml, .env.example
```

## Entwicklung

```bash
# Datenbank
docker run -d --name apprepo-dev-db -e POSTGRES_PASSWORD=apprepo -e POSTGRES_USER=apprepo \
  -e POSTGRES_DB=apprepo -p 5432:5432 postgres:16-alpine

# Backend
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
export APPREPO_ENVIRONMENT=development APPREPO_COOKIE_SECURE=false
alembic upgrade head
python -m app.cli seed-demo
uvicorn app.main:app --reload            # http://127.0.0.1:8000/api/docs

# Tests (eigene Datenbank apprepo_test; Schema wird per Alembic erzeugt)
docker exec apprepo-dev-db createdb -U apprepo apprepo_test
pytest

# Frontend
cd ../frontend
npm ci
npm run dev                              # http://127.0.0.1:5173, Proxy /api → :8000
```

## Lizenz

Siehe [LICENSE](LICENSE).

# Betrieb

Zielplattform: Ubuntu Server 22.04/24.04 mit Docker Engine und Compose-Plugin.

## Komponenten

| Dienst | Image | Aufgabe | Persistenz |
|---|---|---|---|
| `db` | `postgres:16-alpine` | Datenbank | Volume `apprepo_pgdata` |
| `backend` | `apprepo-backend` (lokal gebaut) | FastAPI, führt beim Start `alembic upgrade head` aus | Volume `apprepo_appdata` (`/data/secret_key`) |
| `frontend` | `apprepo-frontend` (lokal gebaut) | nginx: Oberfläche, Proxy `/api`, Rate Limit, CSP | – |

Nur `frontend` veröffentlicht einen Port (Standard `127.0.0.1:8080`). Datenbank und Backend sind
ausschließlich im internen Compose-Netz erreichbar.

Healthchecks:

| Dienst | Prüfung |
|---|---|
| `db` | `pg_isready` |
| `backend` | `GET /api/health/ready` (inkl. Datenbankverbindung) |
| `frontend` | `GET /healthz` |

`docker compose ps` zeigt den Zustand. Startreihenfolge: `db` healthy → `backend` healthy → `frontend`.

## Installation

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2   # oder Docker CE
git clone <repo-url> /opt/apprepo && cd /opt/apprepo
cp .env.example .env && chmod 600 .env
```

`.env` – mindestens setzen:

| Variable | Hinweis |
|---|---|
| `POSTGRES_PASSWORD` | `openssl rand -hex 24`; nur `[A-Za-z0-9]`, da es in die DB-URL eingesetzt wird |
| `APPREPO_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` | erster Platform Administrator, nach dem ersten Login wieder leeren |
| `APPREPO_SECRET_KEY` | optional; leer = wird erzeugt und in `apprepo_appdata` gespeichert |
| `APPREPO_TRUSTED_PROXY_COUNT` | `2`, wenn ein TLS-Proxy vor dem mitgelieferten nginx steht |

```bash
docker compose up -d --build --wait
docker compose logs -f backend
```

Weitere Variablen (alle mit Präfix `APPREPO_`, Standardwerte in `backend/app/core/config.py`):
`SESSION_TTL_HOURS` (12), `SESSION_IDLE_MINUTES` (120), `LOGIN_MAX_FAILURES` (5),
`LOGIN_LOCK_MINUTES` (15), `LOGIN_RATE_PER_MINUTE` (10), `PASSWORD_MIN_LENGTH` (12).
Variablen, die nicht in `docker-compose.yml` stehen, dort unter `backend.environment` ergänzen.

## TLS / Reverse Proxy

Für den Produktivbetrieb ist HTTPS Pflicht (Session-Cookie ist `Secure`). Empfohlen: TLS-Proxy
auf dem Host, AppRepo bleibt auf `127.0.0.1:8080`.

Beispiel nginx auf dem Host (`/etc/nginx/sites-available/apprepo`):

```nginx
server {
    listen 443 ssl http2;
    server_name apprepo.example.org;

    ssl_certificate     /etc/ssl/certs/apprepo.crt;
    ssl_certificate_key /etc/ssl/private/apprepo.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    add_header Strict-Transport-Security "max-age=31536000" always;
    client_max_body_size 2m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
server {
    listen 80;
    server_name apprepo.example.org;
    return 301 https://$host$request_uri;
}
```

Dann in `.env`: `APPREPO_TRUSTED_PROXY_COUNT=2`, `APPREPO_COOKIE_SECURE=true`, anschließend
`docker compose up -d`.

`APPREPO_TRUSTED_PROXY_COUNT` muss exakt der Anzahl der Proxies entsprechen. Ist der Wert zu
hoch, können Clients ihre IP per `X-Forwarded-For` fälschen (Rate Limit, Audit-Log). Ist er zu
niedrig, sehen Rate Limit und Audit-Log nur die IP des Proxys.

## Backup

Gesichert werden müssen:

1. **Datenbank** – alle fachlichen Daten (Mandanten, Benutzer, Applikationen, Audit-Log).
2. **`.env`** – Zugangsdaten (getrennt und verschlüsselt aufbewahren).
3. **`apprepo_appdata`** – nur falls `APPREPO_SECRET_KEY` leer ist. Ohne den Schlüssel bleiben die
   Daten erhalten; lediglich aktive Sessions werden ungültig (Benutzer melden sich neu an).

Installationsdateien liegen nicht in AppRepo (nur Verweise), sie werden separat gesichert.

### Datenbank-Dump (online, konsistent)

```bash
cd /opt/apprepo
mkdir -p backups
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > backups/apprepo-$(date +%F_%H%M).dump
```

Täglich per cron (`/etc/cron.d/apprepo-backup`), 14 Tage aufbewahren:

```cron
30 2 * * * root cd /opt/apprepo && docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/apprepo-$(date +\%F).dump && find backups -name 'apprepo-*.dump' -mtime +14 -delete
```

Backups zusätzlich auf ein anderes System kopieren. Restore regelmäßig testen.

### Secret-Key sichern (falls automatisch erzeugt)

```bash
docker compose cp backend:/data/secret_key backups/secret_key && chmod 600 backups/secret_key
```

## Restore

```bash
cd /opt/apprepo
docker compose stop frontend backend

# Datenbank leeren und Dump einspielen
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' \
  < backups/apprepo-2026-12-04.dump

# optional: Secret-Key zurückspielen (Eigentümer/Rechte für den Backend-Benutzer setzen)
docker compose run -T --rm --no-deps -u 0 --entrypoint sh backend \
  -c 'cat > /data/secret_key && chown apprepo:apprepo /data/secret_key && chmod 600 /data/secret_key' \
  < backups/secret_key

docker compose up -d --wait
```

Stammt der Dump von einer älteren Version, migriert das Backend beim Start automatisch auf den
aktuellen Stand. Ein Dump einer **neueren** Version darf nicht in eine ältere Version eingespielt
werden.

### Neuer Server

`.env` übernehmen, `docker compose up -d --build --wait` (legt leere Datenbank an), dann wie oben
wiederherstellen.

## Update

```bash
cd /opt/apprepo
# 1. Backup (siehe oben)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/pre-update-$(date +%F_%H%M).dump

# 2. Neuen Stand holen
git fetch --tags && git checkout <tag-oder-branch>

# 3. Images bauen und neu starten (Migrationen laufen automatisch beim Backend-Start)
docker compose up -d --build --wait
docker compose logs backend | grep -i -E "migration|error"
```

Rollback: alten Stand auschecken, `docker compose up -d --build`, Pre-Update-Dump wie unter
„Restore“ einspielen (Migrationen sind nicht automatisch rückwärts ausgeführt).

Basis-Images aktualisieren (Sicherheitsupdates):

```bash
docker compose pull db
docker compose build --pull
docker compose up -d --wait
docker image prune -f
```

PostgreSQL-Hauptversion (z. B. 16 → 17) nur per Dump/Restore wechseln: Dump erstellen, Image-Tag in
`docker-compose.yml` ändern, Volume `apprepo_pgdata` entfernen, starten, Dump einspielen.

## Betriebsaufgaben

| Aufgabe | Befehl |
|---|---|
| Status | `docker compose ps` |
| Logs | `docker compose logs -f --tail 200 backend` |
| Neustart | `docker compose restart` |
| Stoppen (Daten bleiben) | `docker compose down` |
| Admin anlegen/entsperren | `docker compose exec backend python -m app.cli create-admin --email <mail>` |
| DB-Konsole | `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'` |

**Achtung:** `docker compose down -v` löscht die Volumes und damit alle Daten.

## Sicherheitshinweise für Produktion

- Nur HTTPS, `APPREPO_COOKIE_SECURE=true`, HSTS am TLS-Proxy.
- `.env` mit `chmod 600`, nicht ins Repository einchecken.
- Bootstrap-Passwort nach dem ersten Login aus `.env` entfernen.
- Port 8080 nur auf `127.0.0.1` binden oder per Firewall (ufw) beschränken.
- API-Tokens mit Ablaufdatum und minimaler Rolle (Read Only) erstellen; ungenutzte widerrufen.
- Audit-Log (Einstellungen → Audit bzw. Plattform) regelmäßig prüfen: fehlgeschlagene Logins,
  Sperren, Rollenänderungen, Token-Erstellung.
- Rate Limits: nginx begrenzt Login auf 10/min pro IP (Burst 5) und die API auf 20/s; das Backend
  zusätzlich Login pro IP und sperrt Konten nach 5 Fehlversuchen für 15 Minuten.
- Backend läuft als unprivilegierter Benutzer (UID 10001).

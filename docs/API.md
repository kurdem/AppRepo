# REST-API

Basis-URL: `https://<host>/api/v1`

| Ressource | URL |
|---|---|
| OpenAPI-Spezifikation | `/api/v1/openapi.json` |
| Swagger UI | `/api/docs` |
| ReDoc | `/api/redoc` |
| Health (Liveness) | `/api/health` |
| Health (Readiness, inkl. DB) | `/api/health/ready` |

Alle Ein- und Ausgaben sind JSON (UTF-8). Unbekannte Felder in Eingaben werden mit `422` abgelehnt.

## Authentifizierung

### API-Token (Automatisierung, Ansible)

Erstellen: Oberfläche → Einstellungen → API-Tokens (Tenant Administrator) oder `POST /api-tokens`.

- Format `ar_<prefix>_<secret>`. Wird nur einmal angezeigt; gespeichert wird nur ein SHA-256-Hash.
- Fest an **einen Mandanten** gebunden; `X-Tenant-ID` wird ignoriert.
- Rolle `read_only` (empfohlen) oder `app_manager`; `tenant_admin` ist nicht zulässig.
- Optionales Ablaufdatum; Widerruf per `DELETE /api-tokens/{id}`.

```bash
curl -H "Authorization: Bearer ar_8d74e8bc_..." https://apprepo.example.org/api/v1/applications
```

### Browser-Session

1. `POST /auth/login` mit `{"email": "...", "password": "..."}` → setzt das HttpOnly-Cookie
   `apprepo_session` und liefert `csrf_token` sowie die Mandantenzugehörigkeiten.
2. Schreibende Anfragen (`POST/PUT/PATCH/DELETE`) senden den Header `X-CSRF-Token: <csrf_token>`.
3. Mandantenbezogene Endpunkte erwarten `X-Tenant-ID: <tenant-uuid>`.
4. `GET /auth/me` liefert Benutzer, Mitgliedschaften und erneut das CSRF-Token.

Ist `must_change_password` gesetzt, ist bis `POST /auth/password` nur `/auth/*` erlaubt (`403`).

## Mandantentrennung

Jede mandantenbezogene Abfrage wird serverseitig auf den Mandanten des Tokens bzw. auf
`X-Tenant-ID` gefiltert; die Mitgliedschaft wird bei jeder Anfrage geprüft. IDs aus anderen
Mandanten liefern `404` (nicht `403`), damit ihre Existenz nicht erkennbar ist.

## Statuscodes

| Code | Bedeutung |
|---|---|
| 200 / 201 / 204 | Erfolg |
| 400 | fachlich ungültig (z. B. letzter Tenant Administrator) |
| 401 | nicht angemeldet, Token ungültig/abgelaufen |
| 403 | Rolle reicht nicht, CSRF fehlt, Passwortänderung erforderlich |
| 404 | nicht vorhanden oder anderer Mandant |
| 409 | Konflikt (Duplikat, z. B. gleiche Version) |
| 422 | Validierungsfehler (`detail` enthält die Felder) |
| 423 | Konto vorübergehend gesperrt |
| 429 | Rate Limit |

Fehlerformat: `{"detail": "Text"}` bzw. bei `422` `{"detail": [{"loc": [...], "msg": "..."}]}`.

## Endpunkte

Rollen: **RO** Read Only, **AM** Application Manager, **TA** Tenant Administrator,
**PA** Platform Administrator. Read Only sieht nur Applikationen und Versionen mit Status
„Freigegeben“ oder „Abgekündigt“.

| Methode | Pfad | Rolle | Zweck |
|---|---|---|---|
| POST | `/auth/login`, `/auth/logout`, `/auth/password` | – | Anmeldung, Abmeldung, Passwort ändern |
| GET | `/auth/me` | – | eigenes Profil |
| GET/POST | `/tenants` | PA | Mandanten |
| GET/PATCH/DELETE | `/tenants/{id}` | PA | Mandant (Löschen nur wenn inaktiv) |
| GET | `/tenant` | RO | aktueller Mandant |
| GET/PUT | `/settings` | RO / TA | Mandanteneinstellungen |
| GET | `/members` | RO | Benutzer des Mandanten (Auswahllisten) |
| GET/POST, PATCH/DELETE | `/users`, `/users/{id}` | TA | Benutzer des Mandanten |
| GET/POST, PATCH/DELETE | `/admin/users`, `/admin/users/{id}` | PA | alle Benutzer |
| PUT/DELETE | `/admin/users/{id}/memberships[/{tenant}]` | PA | Mandantenzuordnungen |
| GET/POST, DELETE | `/api-tokens`, `/api-tokens/{id}` | TA | API-Tokens |
| GET | `/audit`, `/admin/audit` | TA / PA | Audit-Log |
| GET | `/applications` | RO | Liste mit Filtern (s. u.) |
| GET | `/applications/facets` | RO | Werte für Filter (Hersteller, Kategorien, Tags) |
| POST | `/applications` | AM | anlegen |
| GET/PUT/DELETE | `/applications/{id}` | RO / AM / TA | lesen, ändern, löschen |
| GET | `/applications/{id}/changelog` | RO | Änderungsverlauf |
| GET/POST | `/applications/{id}/versions` | RO / AM | Versionen; `clone_from_version_id` übernimmt Daten |
| GET | `/versions` | RO | Versionen mandantenweit |
| GET/PUT/DELETE | `/versions/{id}` | RO / AM / TA | Version |
| GET/PUT | `/versions/{id}/packaging` | RO / AM | Paketierung, Detection, Requirements, MECM, Intune |
| GET/POST, PUT/DELETE | `/versions/{id}/dependencies`, `/dependencies/{id}` | RO / AM | Abhängigkeiten |
| GET/POST, GET/PUT/DELETE | `/versions/{id}/sources`, `/sources/{id}` | RO / AM | Software-Quellen |
| GET | `/issues` | RO | Probleme mandantenweit (Filter `status`, `q`) |
| GET/POST | `/applications/{id}/issues` | RO / AM | Probleme einer Applikation |
| GET | `/versions/{id}/issues` | RO | Probleme einer Version inkl. versionsübergreifender |
| GET/PUT/DELETE | `/issues/{id}` | RO / AM | Problem |
| GET | `/versions/{id}/guide` | RO | Installationsanleitung (alle Abschnitte) |
| PUT | `/versions/{id}/guide/{kind}` | AM | Abschnitt speichern |
| GET/POST, GET/PUT/DELETE | `/applications/{id}/documents`, `/documents/{id}` | RO / AM | weitere Dokumente |
| GET | `/dashboard` | RO | Kennzahlen des Mandanten |
| GET | `/admin/overview` | PA | mandantenübergreifende Übersicht |
| GET | `/search?q=` | RO | Volltextsuche inkl. Befehle, Skripte, Detection Rules, Doku |
| GET | `/automation/versions/{id}` | RO | Version im Ansible-Format |
| GET | `/automation/catalog` | RO | alle Versionen eines Status im Ansible-Format |

### Applikationsliste – Parameter

`q`, `vendor`, `category`, `platform`, `architecture`, `status`, `tag` (jeweils mehrfach möglich),
`owner_user_id`, `without_owner`, `has_open_issues`, `version`, `updated_after`,
`sort` (`name|vendor|status|updated_at`), `order` (`asc|desc`), `limit` (Standard 50, max. 500), `offset`.

Antwort: `{"items": [...], "total": 123, "limit": 50, "offset": 0}`.

## Ansible-Export (Schema v1)

Stabiles Austauschformat, entkoppelt vom internen Datenmodell
(`backend/app/integrations/ansible/export.py`). Änderungen, die nicht abwärtskompatibel sind,
erhöhen `schema_version`.

```
GET /automation/catalog?status=released&status=deprecated&format=yaml
GET /automation/versions/{version_id}?format=json
```

Beispiel (gekürzt):

```yaml
schema_version: 1
generated_at: '2026-12-04T15:08:12+00:00'
tenant:
  id: a2afc6d4-b720-42d9-af39-412f3995af1d
  customer_code: DEMO-A
  name: Contoso AG
applications:
- id: 09f95c30-ebce-4d96-9e5f-1758066946d9
  version_id: 6e418abd-d51b-4645-ad21-a2209462fd7d
  name: Acrobat Reader
  vendor: Adobe
  version: '25.001'
  installer_type: exe
  install_command: setup.exe /sAll /rs /msi EULA_ACCEPT=YES DISABLEDESKTOPSHORTCUT=1
  uninstall_command: msiexec.exe /x {AC76BA86-1031-1033-7760-BC15014EA700} /qn
  detection_method: registry
  owner: paketierer@demo-a.local
  application: {category: Office, platform: windows, architecture: x64, status: released, tags: [pdf], ...}
  release: {vendor_build: null, status: released, release_date: null, ...}
  installer:
    file_name: AcroRdrDCx6425001_de_DE.exe
    type: exe
    silent_install_parameters: /sAll /rs
    ...
  reboot_behavior: may_require
  exit_codes:
  - {code: 0, type: success, description: Erfolgreich}
  - {code: 3010, type: soft_reboot, description: Neustart erforderlich}
  packaging: {method: psadt, psadt_version: 4.1.0, install_command: ..., ...}
  detection:
    method: registry
    rules:
    - {type: registry, hive: HKLM, key: 'SOFTWARE\Adobe\Acrobat Reader\DC\Installer',
       value_name: ProductVersion, check: version, operator: greater_equal, value: '25.001', is_64bit: true}
  requirements: {architectures: [x64], os_min_version: 10.0.19045, min_disk_space_mb: 1500}
  dependencies: []
  sources:
  - {label: Paketierungsablage, type: smb, location: '\\fs01\pakete\demo-a\Adobe_Reader_25.001',
     purpose: packaging_store, content: package, availability: available, sha256: null}
  mecm: {deployment_type: ..., install_behavior: ..., max_runtime_minutes: ..., ...}
  intune: {install_context: ..., restart_behavior: ..., assignment_profiles: [...]}
```

Beispiel-Playbooks: [`automation/ansible/examples`](../automation/ansible/examples).

## Beispiele

```bash
URL=https://apprepo.example.org/api/v1
AUTH="Authorization: Bearer $APPREPO_TOKEN"

# Applikationen mit offenen Problemen
curl -s -H "$AUTH" "$URL/applications?has_open_issues=true&limit=50"

# Suche in Befehlen/Skripten/Doku
curl -s -H "$AUTH" "$URL/search?q=REBOOT%3DReallySuppress"

# Version anlegen (Token mit Rolle app_manager)
curl -s -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"version":"25.002","status":"testing","clone_from_version_id":"<uuid>"}' \
  "$URL/applications/<app-uuid>/versions"
```

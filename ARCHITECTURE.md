# Architektur – AppRepo (Multi-Tenant Application Packaging Repository)

Dieses Dokument beschreibt Projektanalyse, Architekturentscheidungen, Datenmodell,
Sicherheitskonzept und die Vorbereitung für die spätere Automatisierung (Phase 2).

---

## 1. Projektanalyse

### 1.1 Ziel

AppRepo ist die zentrale, mandantenfähige Datenquelle für Softwarepakete. Pro Kunde
(Mandant) wird jede Applikation **versionsgenau** und **strukturiert** dokumentiert,
sodass dieselben Daten

* in Phase 1 als Dokumentation für Administratoren dienen und
* in Phase 2 ohne Umbau als technische Quelle für Ansible (PSADT, MECM, Intune) genutzt werden.

### 1.2 Kernaussagen aus den Anforderungen

| Thema | Konsequenz für die Architektur |
|---|---|
| Mandantentrennung muss serverseitig erzwungen werden | Jede mandantenspezifische Tabelle hat `tenant_id NOT NULL`. Jeder Datenzugriff läuft über einen zentralen Tenant-Kontext, der die Filterung erzwingt. Fremde IDs ergeben `404`, nie `403` (keine Existenz-Leaks). |
| Daten sind später Automatisierungsquelle | Installationsbefehle, Exitcodes, Detection Rules, Requirements, Dependencies sind **typisierte Felder** bzw. **schema-validiertes JSON**, keine Freitexte. |
| Applikation ≠ Version | Getrennte Entitäten. Installation, Paketierung, Quellen und Probleme hängen an der **Version**. |
| Keine Binärdateien | Software liegt in bestehenden Ablagen; AppRepo speichert nur Metadaten, Pfade, Links, SHA256. |
| Keine Zugangsdaten in URLs | Serverseitige Validierung lehnt URLs mit `user:pass@` oder Secret-Query-Parametern (`sig`, `password`, `token`, …) ab. |
| Web-UI und Ansible nutzen dieselbe API | Eine REST-API (`/api/v1`), zwei Authentifizierungsarten (Browser-Session, API-Token), **identische** Berechtigungsprüfung. |
| Betrieb auf Ubuntu mit Docker | Docker Compose: `db`, `backend`, `frontend` (Nginx = Static + Reverse Proxy). |

### 1.3 Abgrenzung MVP

Enthalten: Login, Mandanten, Benutzer/Rollen, Dashboard, Applikationen, Versionen,
Installations- und Paketierungsdokumentation, Probleme, Quellen, Suche, REST-API inkl.
strukturiertem Export, Docker-Deployment.

Nicht enthalten (vorbereitet): Downloads, Ausführung, PSADT-Generierung, MECM-/Intune-Anbindung,
Playbook-Ausführung.

### 1.4 Getroffene Annahmen (bitte prüfen)

1. **„Freigegebene Applikationen“ für Read Only** = Applikationen *und* Versionen mit Status
   `released` (Freigegeben) oder `deprecated` (Abgekündigt, noch im Einsatz). Entwürfe und
   außer Betrieb genommene Einträge sieht die Rolle nicht.
2. **Platform Administrator** ist ein globales Benutzerattribut (`users.is_platform_admin`),
   keine Mandantenrolle. Er kann jeden Mandanten betreten und hat dort Tenant-Admin-Rechte.
3. **Doppelte Feldnennungen** in der Anforderung (z. B. „Installationsparameter“ /
   „Installationsschalter“ / „Silent-Install-Parameter“) wurden zusammengeführt, siehe 4.3.
4. **Return Codes / Exitcodes / Neustartverhalten** werden genau einmal an der Version gepflegt
   und in den Sichten „Installation“, „Paketierung“, „MECM“ und „Intune“ wiederverwendet.

---

## 2. Technologie-Stack

| Schicht | Technologie | Begründung |
|---|---|---|
| Frontend | React 19 + TypeScript + Vite | Vorgabe; schneller Build, statische Auslieferung. |
| UI | Mantine 8 | Vollständige Enterprise-Komponenten (Tabellen, Formulare, Tabs, Code-Blöcke mit Copy, Modals) ohne eigenes Designsystem. Weniger Code als Tailwind+Headless. |
| Datenabruf | TanStack Query | Caching, Invalidierung, Ladezustände. |
| Backend | FastAPI (Python 3.13) | Vorgabe; automatische OpenAPI-Doku, Pydantic-Validierung. |
| ORM / Migration | SQLAlchemy 2 + Alembic | Typisierte Modelle, parametrisierte Queries (SQL-Injection-Schutz), versionierte Migrationen. |
| Datenbank | PostgreSQL 16 | UUID, JSONB, `ILIKE`/Trigram-Suche, robuste Backups (`pg_dump`). |
| Passwort-Hashing | Argon2id (`argon2-cffi`) | Aktueller Standard (OWASP). |
| Reverse Proxy | Nginx (im Frontend-Container) | Static Files, `/api`-Proxy, Rate Limiting, Security-Header. Eine Origin → keine CORS-Komplexität. |
| Deployment | Docker Compose | Vorgabe. |

Nicht gewählt: PostgreSQL Row-Level-Security (zusätzliche Komplexität bei Migrationen und
Connection-Pooling; als spätere Härtung dokumentiert), Microservices (unnötig für den Umfang),
separater Auth-Server/Keycloak (kann später per OIDC ergänzt werden).

---

## 3. Systemarchitektur

```mermaid
flowchart LR
    Browser -- HTTPS --> Proxy[TLS-Terminierung<br/>(Host-Nginx/Traefik, optional)]
    Proxy --> FE[frontend<br/>Nginx: SPA + /api Proxy<br/>Rate Limiting]
    Ansible[Ansible / Skripte<br/>Bearer-Token] --> Proxy
    FE -- /api/* --> BE[backend<br/>FastAPI / Uvicorn]
    BE --> DB[(PostgreSQL<br/>Volume pgdata)]
```

### 3.1 Backend-Module

```
backend/app/
├── core/            Konfiguration, DB-Session, Security (Hashing, Tokens), Fehler, Rate Limit
├── models/          SQLAlchemy-Modelle (eine Datei pro Fachbereich)
├── schemas/         Pydantic-Schemas (API-Verträge, Validierung)
├── auth/            Login/Logout, Sessions, CSRF, API-Token-Auth, Request-Kontext
├── tenancy/         Tenant-Kontext, Rollen & Berechtigungen, tenant-gefilterte Queries
├── services/        Fachlogik: Änderungsverlauf, Audit, Versionssortierung, URL-Prüfung
├── api/v1/          Router: tenants, users, applications, versions, packaging, documents,
│                    issues, sources, dependencies, dashboard, search, settings, tokens
└── integrations/    Automatisierungsschicht (Phase 2): ansible/ – Export-Mapping
```

Abhängigkeitsrichtung: `api → services/tenancy → models`. Die Integrationsschicht liest
ausschließlich über dieselben tenant-gefilterten Queries; sie hat keinen Sonderzugang zur DB.

### 3.2 Request-Ablauf und Mandantentrennung

1. **Authentifizierung** (`auth/deps.py`)
   * Browser: HttpOnly-Session-Cookie → Session in DB (Token nur als SHA-256 gespeichert).
     Bei schreibenden Requests muss `X-CSRF-Token` dem CSRF-Cookie entsprechen
     (Double-Submit + an Session gebunden).
   * Automatisierung: `Authorization: Bearer ar_…` → API-Token (SHA-256 in DB), fest an
     **einen** Mandanten und **eine** Rolle gebunden.
2. **Tenant-Auflösung** (`tenancy/context.py`)
   * Session: Header `X-Tenant-ID`. Mitgliedschaft (`tenant_users`) wird geprüft; Platform
     Admins dürfen jeden Mandanten betreten. Inaktive Mandanten sind für Nicht-Platform-Admins gesperrt.
   * Token: Mandant aus dem Token; ein abweichender Header wird abgelehnt.
3. **Autorisierung**: Router deklarieren die benötigte Berechtigung
   (`require(Perm.APP_WRITE)` …). Die Rolle stammt aus dem Kontext, nie aus dem Request-Body.
4. **Datenzugriff**: Alle Lese-/Schreibzugriffe auf Mandantendaten gehen über
   `TenantContext.get(Model, id)` bzw. `TenantContext.select(Model)`; beide setzen
   `tenant_id = :ctx_tenant` und – für Read Only – den Sichtbarkeitsfilter. Fremde oder
   unsichtbare IDs → `404`.
5. **Referenzprüfung**: Fremdschlüssel aus Requests (Owner, Paketierer, Dependency-Ziel,
   Version eines Problems) werden ebenfalls gegen den Mandanten geprüft. `tenant_id` ist nie
   Teil eines Eingabeschemas.

### 3.3 Rollen und Berechtigungen

| Berechtigung | Read Only | Application Manager | Tenant Admin | Platform Admin |
|---|:-:|:-:|:-:|:-:|
| Freigegebene Apps/Versionen lesen | ✓ | ✓ | ✓ | ✓ |
| Alle Apps/Versionen (inkl. Entwürfe) lesen | | ✓ | ✓ | ✓ |
| Apps, Versionen, Paketierung, Doku, Probleme, Quellen pflegen | | ✓ | ✓ | ✓ |
| Apps/Versionen löschen | | | ✓ | ✓ |
| Benutzer des Mandanten verwalten | | | ✓ | ✓ |
| Mandanteneinstellungen, API-Tokens | | | ✓ | ✓ |
| Mandanten anlegen/verwalten, alle Benutzer, globale Übersicht | | | | ✓ |

Schutzregeln Benutzerverwaltung: Ein Tenant Admin kann Passwort, Name und Aktiv-Status nur
von Benutzern ändern, die **ausschließlich** seinem Mandanten angehören (sonst könnte er
Konten anderer Kunden übernehmen). Der letzte Tenant Admin eines Mandanten kann nicht
entfernt oder herabgestuft werden.

---

## 4. Datenmodell

Alle IDs sind UUIDs. Alle mandantenspezifischen Tabellen tragen `tenant_id` (FK, indiziert).
Zeitstempel sind `timestamptz` (UTC).

```mermaid
erDiagram
    TENANT ||--o{ TENANT_USER : hat
    USER ||--o{ TENANT_USER : ist
    ROLE ||--o{ TENANT_USER : definiert
    TENANT ||--o{ APPLICATION : besitzt
    TENANT ||--o{ API_TOKEN : besitzt
    APPLICATION ||--o{ APPLICATION_TAG : hat
    APPLICATION ||--o{ APPLICATION_VERSION : hat
    APPLICATION ||--o{ APPLICATION_DOCUMENT : "allg. Doku"
    APPLICATION ||--o{ APPLICATION_ISSUE : hat
    APPLICATION ||--o{ APPLICATION_CHANGE_LOG : protokolliert
    APPLICATION_VERSION ||--|| VERSION_PACKAGING : hat
    APPLICATION_VERSION ||--o{ APPLICATION_SOURCE : hat
    APPLICATION_VERSION ||--o{ APPLICATION_DOCUMENT : "Install.-Anleitung"
    APPLICATION_VERSION ||--o{ APPLICATION_ISSUE : betrifft
    APPLICATION_VERSION ||--o{ APPLICATION_DEPENDENCY : benötigt
    APPLICATION ||--o{ APPLICATION_DEPENDENCY : "ist Ziel von"
    USER ||--o{ SESSION : hat
```

### 4.1 Plattform & Identität

| Tabelle | Wichtige Felder |
|---|---|
| `tenants` | `name`, `customer_code` (unique), `description`, `contact_name`, `contact_email`, `contact_phone`, `status` (`active`/`inactive`), `settings` (JSONB), `created_at`, `updated_at` |
| `users` | `email` (unique, lower-case), `display_name`, `password_hash` (Argon2id), `is_platform_admin`, `is_active`, `must_change_password`, `failed_login_count`, `locked_until`, `last_login_at` |
| `roles` | `code` (`tenant_admin`, `app_manager`, `read_only`), `name`, `description` – Stammdaten per Migration |
| `tenant_users` | `tenant_id`, `user_id`, `role_id`; unique (`tenant_id`, `user_id`) |
| `sessions` | `user_id`, `token_hash`, `csrf_hash`, `expires_at`, `last_seen_at`, `ip`, `user_agent` |
| `api_tokens` | `tenant_id`, `name`, `prefix`, `token_hash`, `role_id` (nur `read_only`/`app_manager`), `expires_at`, `last_used_at`, `revoked_at`, `created_by` |
| `audit_log` | `tenant_id?`, `user_id?`, `api_token_id?`, `action`, `entity_type`, `entity_id`, `ip`, `details` (JSONB) |

### 4.2 Applikation

`applications`: `name`, `vendor`, `description` (Markdown), `category`, `owner_user_id`
(Benutzer des Mandanten), `technical_contact`, `business_contact`, `vendor_website`,
`download_website`, `internal_download_path`, `repository_link`, `support_url`,
`license_info`, `platform` (`windows`, `macos`, `linux`, `multi`), `architecture`
(`x86`, `x64`, `arm64`, `neutral`, `multi`), `status` (`in_preparation`, `released`,
`deprecated`, `retired`), `created_at/by`, `updated_at/by`.
Unique: (`tenant_id`, `vendor`, `name`).

`application_tags`: (`application_id`, `name`) unique; Tags werden normalisiert (lower-case).

### 4.3 Version (inkl. strukturierter Installationsdaten)

`application_versions`:

| Gruppe | Felder |
|---|---|
| Version | `version`, `vendor_build`, `release_date`, `packaging_date`, `end_of_support_date`, `status` (`planned`, `in_packaging`, `testing`, `released`, `deprecated`, `retired`), `change_description`, `packager_user_id` |
| Installation | `installer_file_name`, `installer_type` (`msi`, `exe`, `msix`, `appx`, `script`, `other`), `install_command`, `install_parameters`, `silent_install_parameters`, `uninstall_command`, `uninstall_parameters`, `repair_command`, `repair_parameters`, `reboot_behavior` (`none`, `may_require`, `requires`, `forces`, `suppressed`), `exit_codes` (JSONB) |

Zusammenführung der Anforderungsfelder: *Installationsparameter* + *Installationsschalter* →
`install_parameters`; *Silent-Install-Parameter* → `silent_install_parameters`;
*Deinstallationsparameter* + *Uninstall-Parameter* → `uninstall_parameters`.

`exit_codes` – validiertes JSON:
```json
[{"code": 0, "type": "success", "description": "Erfolgreich"},
 {"code": 3010, "type": "soft_reboot", "description": "Neustart erforderlich"}]
```
`type` ∈ `success`, `soft_reboot`, `hard_reboot`, `retry`, `failure` (entspricht MECM/Intune).

Unique: (`application_id`, `version`).

### 4.4 Paketierung (1:1 zur Version) – `version_packaging`

| Gruppe | Felder |
|---|---|
| Allgemein | `packaging_method` (`psadt`, `native_msi`, `msix`, `script`, `repackaged`, `other`), `packaging_tools`, `psadt_version`, `install_script`, `uninstall_script`, `package_install_command`, `package_uninstall_command` |
| Detection | `detection_method` (`msi_product_code`, `registry`, `file`, `script`), `detection_rules` (JSONB, validiert) |
| Requirements | `requirements` (JSONB: `os_min_version`, `architectures[]`, `min_disk_space_mb`, `min_memory_mb`, `additional[]`) |
| MECM | `mecm_deployment_type` (`msi`, `script`, `msix`), `mecm_install_behavior` (`system`, `user`, `system_if_no_user`), `mecm_logon_requirement` (`only_logged_on`, `whether_or_not`, `only_not_logged_on`), `mecm_user_interaction` (`hidden`, `normal`, `minimized`, `maximized`), `mecm_max_runtime_minutes`, `mecm_estimated_runtime_minutes`, `mecm_notes` |
| Intune | `intune_install_context` (`system`, `user`), `intune_restart_behavior` (`based_on_return_code`, `allow`, `suppress`, `force`), `intune_assignment_profiles` (JSONB, Liste), `intune_notes` |

`package_install_command` ist der Befehl, den MECM/Intune ausführen (z. B. PSADT-Aufruf);
`install_command` an der Version ist der native Herstellerbefehl.

`detection_rules` – Beispiel:
```json
[{"type": "msi", "product_code": "{AC76BA86-...}", "product_version": "25.001", "operator": "greater_equal"},
 {"type": "registry", "hive": "HKLM", "key": "SOFTWARE\\Vendor\\App", "value_name": "Version",
  "check": "version", "operator": "greater_equal", "value": "25.001", "is_64bit": true},
 {"type": "file", "path": "%ProgramFiles%\\App", "file_name": "app.exe", "check": "version",
  "operator": "greater_equal", "value": "25.1.0"},
 {"type": "script", "language": "powershell", "script": "..."}]
```

### 4.5 Abhängigkeiten – `application_dependencies`

`version_id` (abhängige Version), `depends_on_application_id` (App im **selben** Mandanten)
**oder** `external_name`, `min_version`, `dependency_type` (`requires`, `optional`),
`auto_install`, `notes`.

### 4.6 Dokumentation – `application_documents`

`application_id`, `version_id?`, `kind`, `title`, `content` (Markdown), `sort_order`.
`kind` ∈ `preparation`, `prerequisites`, `installation`, `configuration`,
`post_installation`, `validation` (Installationsanleitung, je Version max. einmal) und
`general` (beliebig viele allgemeine Dokumente, App- oder Versionsebene).

### 4.7 Probleme – `application_issues`

`application_id`, `version_id?` (betroffene Version), `is_cross_version`, `title`,
`description`, `symptom`, `error_message`, `cause`, `resolution`, `workaround`, `status`
(`open`, `in_progress`, `resolved`, `workaround`, `not_reproducible`), `reported_on`,
`responsible_user_id`. Probleme hängen immer an der Applikation – dadurch bleiben sie nach
einem Versionswechsel sichtbar. Versionsübergreifende Probleme werden bei jeder Version angezeigt.

### 4.8 Quellen – `application_sources`

`version_id`, `label`, `source_type` (`vendor_download`, `internal_https`, `smb`,
`sharepoint`, `onedrive`, `azure_blob`, `other_url`), `location`, `purpose`
(`vendor_original`, `internal_download`, `packaging_store`, `production_store`, `archive`,
`other`), `content_kind` (`original`, `package`), `description`, `access_notes`,
`availability` (`available`, `unavailable`, `unknown`), `sha256`, `last_verified_at`.
Validierung: Format passend zum Typ (`\\server\share` für SMB, `https://` sonst), keine
Credentials, SHA256 = 64 Hex-Zeichen.

### 4.9 Änderungsverlauf – `application_change_log`

`application_id`, `version_id?`, `entity_type`, `entity_id`, `action`
(`create`, `update`, `delete`), `changes` (JSONB `{feld: [alt, neu]}`), `user_id?`,
`api_token_id?`, `created_at`. Wird zentral im Service geschrieben, nicht per DB-Trigger,
damit Benutzer/Token zuverlässig zugeordnet sind.

---

## 5. Sicherheit

| Maßnahme | Umsetzung |
|---|---|
| Passwörter | Argon2id, Mindestlänge 12, Rehash bei Parameteränderung |
| Brute Force | Nginx `limit_req` auf `/api/v1/auth/login` und `/api/`, zusätzlich In-App-Limit pro IP und Konto-Sperre nach 5 Fehlversuchen (15 min) |
| Sessions | Zufallstoken (256 bit), nur Hash in DB, HttpOnly + Secure + SameSite=Lax, absolute + Idle-Timeouts, Logout löscht Session |
| CSRF | Double-Submit-Token, an Session gebunden, Pflicht bei allen schreibenden Session-Requests |
| API-Tokens | 256 bit, nur Hash gespeichert, einmalige Anzeige, Mandant + Rolle fix, Ablaufdatum, widerrufbar |
| SQL Injection | Ausschließlich SQLAlchemy-Ausdrücke mit Bind-Parametern; `ILIKE`-Muster werden escaped |
| XSS | React escaped Ausgaben; Markdown ohne Raw-HTML; CSP-Header; keine `dangerouslySetInnerHTML` |
| Mandantentrennung | Zentraler Tenant-Kontext, 404 bei fremden IDs, Referenzprüfung, automatisierte Isolationstests |
| Secrets | Ausschließlich über `.env`/Umgebung; App startet in Produktion nicht mit Default-Secret |
| Audit | Login/Logout/Fehlversuche, Benutzer-, Rollen-, Mandanten-, Token-Änderungen in `audit_log` |
| Header | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy` |

---

## 6. Vorbereitung Automatisierung (Phase 2)

```mermaid
flowchart LR
    DB[(AppRepo DB)] --> API[/REST API v1/]
    API --> EXP[/automation/… Export<br/>Schema v1, JSON/YAML/]
    EXP --> ANS[Ansible<br/>uri-Modul / Inventory-Plugin]
    ANS --> PSADT[PSADT-Paket]
    ANS --> MECM[MECM-Applikation]
    ANS --> INT[Intune Win32 App]
```

* `integrations/ansible/export.py` bildet Version + Paketierung + Quellen + Dependencies auf
  ein stabiles, versioniertes Austauschformat ab (`schema_version: 1`). Änderungen am
  internen Modell brechen so keine Playbooks.
* Endpunkte (MVP, nur lesend):
  * `GET /api/v1/automation/versions/{id}?format=json|yaml` – eine Version als Ansible-Variablen
  * `GET /api/v1/automation/catalog?format=json|yaml` – alle freigegebenen Versionen des Mandanten
* Ansible authentifiziert sich mit einem Read-Only-API-Token des Mandanten.
* Später ergänzbar ohne Datenmodell-Umbau: Generatoren (`integrations/psadt`,
  `integrations/mecm`, `integrations/intune`), Job-Tabelle für Paketierungsläufe,
  Webhooks bei Statuswechsel `released`.

Beispiel-Export: siehe [docs/API.md](docs/API.md).

## 7. Deployment

```
Client ──HTTPS──▶ TLS-Proxy (Host) ──▶ frontend (nginx :8080) ──/api──▶ backend (uvicorn :8000) ──▶ db (PostgreSQL)
```

* Nur `frontend` veröffentlicht einen Port (Standard `127.0.0.1:8080`), `backend` und `db` liegen im internen Compose-Netz.
* Das Backend führt beim Start `alembic upgrade head` aus; die Initialisierung (Rollen, Bootstrap-Admin) ist per
  PostgreSQL Advisory Lock gegen parallele Worker abgesichert.
* Persistenz: Volume `pgdata` (Datenbank), Volume `appdata` (automatisch erzeugter `secret_key`, falls nicht per `.env` gesetzt).
* Healthchecks auf allen drei Diensten; Startreihenfolge über `depends_on: condition: service_healthy`.

Installation, TLS, Backup/Restore und Update: [docs/OPERATIONS.md](docs/OPERATIONS.md).

# Umsetzungsplan

Jeder Schritt endet in einem lauffähigen, getesteten Zustand und einem eigenen Commit.

| # | Schritt | Ergebnis | Status |
|---|---|---|---|
| 1 | Analyse, Architektur, Datenmodell, Projektstruktur | `ARCHITECTURE.md`, dieser Plan | erledigt |
| 2 | Backend-Grundgerüst | Config, DB, Modelle, Alembic-Initialmigration, Healthcheck | erledigt |
| 3 | Authentifizierung & Mandantenkontext | Login/Logout, Sessions, CSRF, API-Tokens, Rollen, Tenant-Kontext, Rate Limit, Audit | erledigt |
| 4 | Plattform-Verwaltung | Mandanten-CRUD, Benutzerverwaltung (global + mandantenbezogen), Einstellungen | erledigt |
| 5 | Fachmodule | Applikationen, Tags, Versionen (inkl. Klonen), Paketierung, Dokumente, Probleme, Quellen, Dependencies, Änderungsverlauf | erledigt |
| 6 | Dashboard & Suche | Kennzahlen je Mandant, mandantenübergreifende Übersicht, Volltextsuche inkl. technischer Doku | erledigt |
| 7 | Automatisierungsschicht | Export JSON/YAML (Schema v1), Ansible-Beispiel | erledigt |
| 8 | Tests | Isolation (URL/ID-Manipulation, Token-Bindung), Rollen, CSRF, Validierung, Fachlogik | erledigt |
| 9 | Frontend | Alle 14 Seiten, deutsche Oberfläche, responsive | erledigt |
| 10 | Docker & Betrieb | Dockerfiles, Compose, Healthchecks, Volumes, Backup/Restore/Update-Doku | erledigt |

## Phase 2 (nicht Bestandteil des MVP)

1. Ansible-Collection mit Inventory-Plugin (`apprepo.inventory`), das `/automation/catalog` liest.
2. Generator PSADT (`Invoke-AppDeployToolkit.ps1` aus Version + Paketierung).
3. Generator MECM (PowerShell `New-CMApplication`/`Add-CMScriptDeploymentType` Parameter-Sets).
4. Generator Intune (Win32-App-JSON für Graph API, `IntuneWinAppUtil`).
5. Job-Tabelle + Statusrückmeldung von Ansible an AppRepo.
6. Optional: OIDC/Entra ID Login, PostgreSQL Row-Level-Security als zusätzliche Isolationsschicht.

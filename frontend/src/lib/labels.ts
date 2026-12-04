// Deutsche Bezeichnungen für alle Wertelisten (Backend: app/models/enums.py)

type Labels = Record<string, string>;

export const ROLE: Labels = {
  tenant_admin: 'Tenant Administrator',
  app_manager: 'Application Manager',
  read_only: 'Read Only',
};

export const TENANT_STATUS: Labels = { active: 'Aktiv', inactive: 'Inaktiv' };

export const APP_STATUS: Labels = {
  in_preparation: 'In Vorbereitung',
  released: 'Freigegeben',
  deprecated: 'Abgekündigt',
  retired: 'Außer Betrieb',
};

export const VERSION_STATUS: Labels = {
  planned: 'Geplant',
  in_packaging: 'In Paketierung',
  testing: 'Test',
  released: 'Freigegeben',
  deprecated: 'Abgekündigt',
  retired: 'Außer Betrieb',
};

export const PLATFORM: Labels = { windows: 'Windows', macos: 'macOS', linux: 'Linux', multi: 'Plattformübergreifend' };
export const ARCHITECTURE: Labels = { x86: 'x86', x64: 'x64', arm64: 'ARM64', neutral: 'Neutral', multi: 'Mehrere' };

export const INSTALLER_TYPE: Labels = {
  msi: 'MSI',
  exe: 'EXE',
  msix: 'MSIX',
  appx: 'APPX',
  script: 'Script',
  other: 'Sonstige',
};

export const REBOOT: Labels = {
  none: 'Kein Neustart',
  may_require: 'Neustart ggf. erforderlich',
  requires: 'Neustart erforderlich',
  forces: 'Erzwingt Neustart',
  suppressed: 'Neustart unterdrückt',
};

export const EXIT_CODE_TYPE: Labels = {
  success: 'Erfolg',
  soft_reboot: 'Soft Reboot',
  hard_reboot: 'Hard Reboot',
  retry: 'Wiederholen',
  failure: 'Fehler',
};

export const PACKAGING_METHOD: Labels = {
  psadt: 'PSADT',
  native_msi: 'Natives MSI',
  msix: 'MSIX',
  script: 'Skript',
  repackaged: 'Repaketiert',
  other: 'Sonstiges',
};

export const DETECTION_METHOD: Labels = {
  msi_product_code: 'MSI Product Code',
  registry: 'Registry',
  file: 'Datei/Ordner',
  script: 'Skript',
};

export const MECM_DEPLOYMENT_TYPE: Labels = { msi: 'Windows Installer (MSI)', script: 'Script Installer', msix: 'MSIX' };
export const MECM_INSTALL_BEHAVIOR: Labels = {
  system: 'Für System installieren',
  user: 'Für Benutzer installieren',
  system_if_no_user: 'System, falls kein Benutzer angemeldet',
};
export const MECM_LOGON: Labels = {
  only_logged_on: 'Nur wenn Benutzer angemeldet',
  whether_or_not: 'Unabhängig von Anmeldung',
  only_not_logged_on: 'Nur wenn kein Benutzer angemeldet',
};
export const MECM_INTERACTION: Labels = { hidden: 'Ausgeblendet', normal: 'Normal', minimized: 'Minimiert', maximized: 'Maximiert' };
export const INSTALL_CONTEXT: Labels = { system: 'System', user: 'Benutzer' };
export const INTUNE_RESTART: Labels = {
  based_on_return_code: 'Abhängig vom Rückgabecode',
  allow: 'Neustart zulassen',
  suppress: 'Keine Aktion',
  force: 'Neustart erzwingen',
};

export const DEPENDENCY_TYPE: Labels = { requires: 'Erforderlich', optional: 'Optional' };

export const ISSUE_STATUS: Labels = {
  open: 'Offen',
  in_progress: 'In Bearbeitung',
  resolved: 'Gelöst',
  workaround: 'Workaround vorhanden',
  not_reproducible: 'Nicht reproduzierbar',
};

export const SOURCE_TYPE: Labels = {
  vendor_download: 'Hersteller-Downloadseite',
  internal_https: 'Interner HTTPS-Download',
  smb: 'SMB-Freigabe',
  sharepoint: 'SharePoint-Link',
  onedrive: 'OneDrive-Link',
  azure_blob: 'Azure Blob Storage',
  other_url: 'Sonstige URL',
};

export const SOURCE_PURPOSE: Labels = {
  vendor_original: 'Originalquelle Hersteller',
  internal_download: 'Interner Downloadpfad',
  packaging_store: 'Paketierungsablage',
  production_store: 'Produktionsablage',
  archive: 'Archivablage',
  other: 'Sonstiges',
};

export const CONTENT_KIND: Labels = { original: 'Originalsoftware', package: 'Paket' };
export const AVAILABILITY: Labels = { available: 'Verfügbar', unavailable: 'Nicht verfügbar', unknown: 'Unbekannt' };

export const CHANGE_ACTION: Labels = { create: 'Angelegt', update: 'Geändert', delete: 'Gelöscht' };
export const ENTITY_TYPE: Labels = {
  application: 'Applikation',
  version: 'Version',
  packaging: 'Paketierung',
  dependency: 'Abhängigkeit',
  source: 'Quelle',
  issue: 'Problem',
  document: 'Dokument',
  guide: 'Installationsanleitung',
};

export const SEARCH_TYPE: Labels = {
  application: 'Applikation',
  version: 'Version',
  packaging: 'Paketierung',
  issue: 'Problem',
  document: 'Dokumentation',
  source: 'Quelle',
};

export function options(labels: Labels) {
  return Object.entries(labels).map(([value, label]) => ({ value, label }));
}

export function label(labels: Labels, value: string | null | undefined): string {
  if (!value) return '–';
  return labels[value] ?? value;
}

export const STATUS_COLOR: Record<string, string> = {
  in_preparation: 'gray',
  planned: 'gray',
  in_packaging: 'blue',
  testing: 'yellow',
  released: 'green',
  deprecated: 'orange',
  retired: 'dark',
  open: 'red',
  in_progress: 'blue',
  resolved: 'green',
  workaround: 'yellow',
  not_reproducible: 'gray',
  active: 'green',
  inactive: 'gray',
  available: 'green',
  unavailable: 'red',
  unknown: 'gray',
};

export function formatDate(value: string | null | undefined): string {
  if (!value) return '–';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return value.length <= 10 ? d.toLocaleDateString('de-DE') : d.toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' });
}

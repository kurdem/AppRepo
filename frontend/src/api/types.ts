// Typen entsprechend der Backend-Schemas (app/schemas/*.py)

export type Role = 'tenant_admin' | 'app_manager' | 'read_only';

export interface UserRef {
  id: string;
  display_name: string;
  email: string;
}

export interface Membership {
  tenant_id: string;
  tenant_name: string;
  customer_code: string;
  tenant_status: string;
  role: Role;
}

export interface Me {
  id: string;
  email: string;
  display_name: string;
  is_platform_admin: boolean;
  must_change_password: boolean;
  memberships: Membership[];
  csrf_token: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Tenant {
  id: string;
  name: string;
  customer_code: string;
  description: string | null;
  contact_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  status: 'active' | 'inactive';
  created_at: string;
  updated_at: string;
}

export interface TenantSettings {
  categories: string[];
  default_platform: string;
  default_architecture: string;
  default_psadt_version: string | null;
  intune_assignment_profiles: string[];
  eos_warning_days: number;
}

export interface TenantMember {
  user_id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  role: Role;
  last_login_at: string | null;
  other_tenant_count: number;
}

export interface UserAdmin {
  id: string;
  email: string;
  display_name: string;
  is_platform_admin: boolean;
  is_active: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  created_at: string;
  memberships: Membership[];
}

export interface ApiToken {
  id: string;
  name: string;
  prefix: string;
  role: Role;
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  token?: string;
}

export interface AuditEntry {
  id: string;
  tenant_id: string | null;
  user_id: string | null;
  user_email: string | null;
  api_token_id: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  ip: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationListItem {
  id: string;
  name: string;
  vendor: string;
  category: string | null;
  platform: string;
  architecture: string;
  status: string;
  owner: UserRef | null;
  tags: string[];
  version_count: number;
  latest_version: string | null;
  open_issue_count: number;
  updated_at: string;
}

export interface ApplicationInput {
  name: string;
  vendor: string;
  description: string | null;
  category: string | null;
  owner_user_id: string | null;
  technical_contact: string | null;
  business_contact: string | null;
  vendor_website: string | null;
  download_website: string | null;
  internal_download_path: string | null;
  repository_link: string | null;
  support_url: string | null;
  license_info: string | null;
  platform: string;
  architecture: string;
  status: string;
  tags: string[];
}

export interface Application extends ApplicationInput {
  id: string;
  owner: UserRef | null;
  created_at: string;
  updated_at: string;
  created_by_user: UserRef | null;
  updated_by_user: UserRef | null;
}

export interface ExitCode {
  code: number;
  type: string;
  description: string | null;
}

export interface VersionInput {
  version: string;
  vendor_build: string | null;
  release_date: string | null;
  packaging_date: string | null;
  end_of_support_date: string | null;
  status: string;
  change_description: string | null;
  packager_user_id: string | null;
  installer_file_name: string | null;
  installer_type: string;
  install_command: string | null;
  install_parameters: string | null;
  silent_install_parameters: string | null;
  uninstall_command: string | null;
  uninstall_parameters: string | null;
  repair_command: string | null;
  repair_parameters: string | null;
  reboot_behavior: string;
  exit_codes: ExitCode[];
}

export interface Version extends VersionInput {
  id: string;
  application_id: string;
  packager: UserRef | null;
  created_at: string;
  updated_at: string;
}

export interface VersionListItem {
  id: string;
  application_id: string;
  application_name: string | null;
  application_vendor: string | null;
  version: string;
  vendor_build: string | null;
  status: string;
  installer_type: string;
  release_date: string | null;
  packaging_date: string | null;
  end_of_support_date: string | null;
  open_issue_count: number;
  updated_at: string;
}

export type DetectionRule = Record<string, unknown> & { type: 'msi' | 'registry' | 'file' | 'script' };

export interface Requirements {
  os_min_version: string | null;
  architectures: string[];
  min_disk_space_mb: number | null;
  min_memory_mb: number | null;
  additional: string[];
}

export interface Packaging {
  packaging_method: string | null;
  packaging_tools: string | null;
  psadt_version: string | null;
  install_script: string | null;
  uninstall_script: string | null;
  package_install_command: string | null;
  package_uninstall_command: string | null;
  detection_method: string | null;
  detection_rules: DetectionRule[];
  requirements: Requirements;
  mecm_deployment_type: string | null;
  mecm_install_behavior: string | null;
  mecm_logon_requirement: string | null;
  mecm_user_interaction: string | null;
  mecm_max_runtime_minutes: number | null;
  mecm_estimated_runtime_minutes: number | null;
  mecm_notes: string | null;
  intune_install_context: string | null;
  intune_restart_behavior: string | null;
  intune_assignment_profiles: string[];
  intune_notes: string | null;
  updated_at?: string | null;
}

export interface Dependency {
  id: string;
  version_id: string;
  depends_on_application_id: string | null;
  depends_on_application_name: string | null;
  external_name: string | null;
  min_version: string | null;
  dependency_type: string;
  auto_install: boolean;
  notes: string | null;
}

export interface DocumentItem {
  id: string;
  application_id: string;
  version_id: string | null;
  kind: string;
  title: string;
  content: string;
  sort_order: number;
  updated_at: string;
}

export interface IssueInput {
  title: string;
  version_id: string | null;
  is_cross_version: boolean;
  description: string | null;
  symptom: string | null;
  error_message: string | null;
  cause: string | null;
  resolution: string | null;
  workaround: string | null;
  status: string;
  reported_on: string | null;
  responsible_user_id: string | null;
}

export interface Issue extends IssueInput {
  id: string;
  application_id: string;
  application_name: string | null;
  version: string | null;
  responsible: UserRef | null;
  created_at: string;
  updated_at: string;
}

export interface SourceInput {
  label: string;
  source_type: string;
  location: string;
  purpose: string;
  content_kind: string;
  description: string | null;
  access_notes: string | null;
  availability: string;
  sha256: string | null;
  last_verified_at: string | null;
}

export interface Source extends SourceInput {
  id: string;
  version_id: string;
  updated_at: string;
}

export interface ChangeLogEntry {
  id: string;
  application_id: string;
  version_id: string | null;
  entity_type: string;
  entity_id: string;
  action: string;
  summary: string | null;
  changes: Record<string, [unknown, unknown]>;
  user: UserRef | null;
  api_token_id: string | null;
  created_at: string;
}

export interface AppRef {
  id: string;
  name: string;
  vendor: string;
  status: string;
  info: string | null;
}

export interface VersionRef {
  id: string;
  application_id: string;
  application_name: string;
  version: string;
  status: string;
  end_of_support_date: string | null;
}

export interface Kpi<T> {
  count: number;
  items: T[];
}

export interface Dashboard {
  application_count: number;
  version_count: number;
  open_issue_count: number;
  without_owner: Kpi<AppRef>;
  without_install_docs: Kpi<AppRef>;
  without_current_version: Kpi<AppRef>;
  with_open_issues: Kpi<AppRef>;
  expiring_versions: Kpi<VersionRef>;
  recently_updated: AppRef[];
}

export interface TenantOverview {
  tenant_id: string;
  name: string;
  customer_code: string;
  status: string;
  user_count: number;
  application_count: number;
  version_count: number;
  open_issue_count: number;
  apps_without_owner: number;
  last_change: string | null;
}

export interface SearchHit {
  type: 'application' | 'version' | 'packaging' | 'issue' | 'document' | 'source';
  application_id: string;
  application_name: string;
  version_id: string | null;
  version: string | null;
  object_id: string;
  title: string;
  field: string;
  snippet: string;
}

export interface Facets {
  vendors: string[];
  categories: string[];
  tags: string[];
}

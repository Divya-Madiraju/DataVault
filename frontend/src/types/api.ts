export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_email_verified: boolean;
  is_superadmin: boolean;
  mfa_enabled: boolean;
  avatar_url?: string | null;
  last_login_at?: string | null;
  created_at: string;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  storage_quota_bytes: number;
  retention_days: number;
  role?: string | null;
}

export interface MeResponse {
  user: User;
  organization: OrganizationSummary | null;
  role: string | null;
  permissions: string[];
  organizations: OrganizationSummary[];
}

export interface TokenPairResponse {
  access_token?: string | null;
  refresh_token?: string | null;
  token_type: string;
  expires_in: number;
  mfa_required: boolean;
  challenge_token?: string | null;
  user?: User | null;
  organization_id?: string | null;
  role?: string | null;
  permissions: string[];
}

export interface DatasetItem {
  id: string;
  organization_id: string;
  owner_id: string;
  owner_name?: string | null;
  folder_id?: string | null;
  name: string;
  description?: string | null;
  file_format: string;
  file_size_bytes: number;
  row_count?: number | null;
  column_count?: number | null;
  current_version: number;
  current_version_id?: string | null;
  validation_status: string;
  quality_score?: number | null;
  classification: string;
  visibility: string;
  is_archived: boolean;
  is_synthetic: boolean;
  access_count: number;
  is_favorite: boolean;
  tags: string[];
  last_accessed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

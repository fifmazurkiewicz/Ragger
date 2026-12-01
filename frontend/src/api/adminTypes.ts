export type AdminScope = "read" | "write";

export type AdminGroup = {
  group_id: string;
  name: string;
  created_at: string;
};

export type AdminApplication = {
  app_name: string;
  groups: AdminGroup[];
  active_keys: number;
};

export type AdminKeyInfo = {
  key_id: string;
  app_name: string;
  group_ids: string[];
  scopes: AdminScope[];
  rate_limit_per_minute: number;
  created_at: string;
  revoked_at: string | null;
  rotated_from?: string | null;
  expires_at?: string | null;
};

export type AdminIssuedKey = AdminKeyInfo & { key: string };

export type AdminPrompt = {
  name: string;
  body: string;
  default_body: string;
  overridden: boolean;
  updated_at: string | null;
};

export type AdminUserRole = "admin" | "user";

export type AdminUser = {
  id: string;
  login: string;
  role: AdminUserRole;
};

export type AdminListResponse<T> = { items: T[] };

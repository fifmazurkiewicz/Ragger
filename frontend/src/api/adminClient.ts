import {
  AUTH_SESSION_CHANGED_EVENT,
  fetchJson,
  httpFetch,
  HttpError,
  parseApiError,
} from "./http";
import type { ApiError } from "./types";
import type {
  AdminApplication,
  AdminGroup,
  AdminIssuedKey,
  AdminKeyInfo,
  AdminListResponse,
  AdminPrompt,
  AdminScope,
  AdminUser,
  AdminUserRole,
} from "./adminTypes";

export function describeAdminHttpError(
  status: number,
  body?: ApiError | null,
): string {
  const detail = body?.detail ?? body?.error;
  if (body?.error === "unknown_user") return "Nie ma takiego użytkownika.";
  if (body?.error === "unknown_group") return "Nie ma takiej grupy.";
  if (body?.error === "login_taken") return "Ten login jest już zajęty.";
  if (body?.error === "auth_not_configured") {
    return "Konta użytkowników są niedostępne — zaloguj się kontem admina (nie sesją dev ADMIN_LOGIN).";
  }
  switch (status) {
    case 403:
      return "Brak uprawnień — wymagane konto z rolą admin.";
    case 422:
      return "Nieprawidłowe dane (login: litery, cyfry, . _ @ + -; hasło: 12–256 znaków).";
    case 404:
    case 405:
      return (
        "Admin API nie jest jeszcze zamontowane na backendzie (kontrakt: docs/api/admin.openapi.yaml)." +
        (detail ? ` ${detail}` : "")
      );
    case 401:
      return detail ?? "Wymagana sesja administratora.";
    case 503:
      if (body?.error === "admin_not_configured") {
        return "Logowanie admina wyłączone — ustaw ADMIN_LOGIN, ADMIN_PASSWORD i sekret sesji w backendzie (.env).";
      }
      return detail ?? "Usługa niedostępna.";
    case 409:
      return (
        detail ?? "Konflikt (np. grupa już istnieje lub klucz unieważniony)."
      );
    default:
      return detail ?? `HTTP ${status}`;
  }
}

export async function adminLogin(
  login: string,
  password: string,
  signal?: AbortSignal,
): Promise<{ status: string }> {
  const result = await fetchJson<{ status: string }>("/v1/admin/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ login, password }),
    signal,
  });
  window.dispatchEvent(new Event(AUTH_SESSION_CHANGED_EVENT));
  return result;
}

export async function adminLogout(signal?: AbortSignal): Promise<void> {
  try {
    await fetchJson<{ status: string }>("/v1/admin/logout", {
      method: "POST",
      signal,
    });
  } finally {
    window.dispatchEvent(new Event(AUTH_SESSION_CHANGED_EVENT));
  }
}

export async function listAdminGroups(
  signal?: AbortSignal,
): Promise<AdminGroup[]> {
  const data = await fetchJson<AdminListResponse<AdminGroup>>(
    "/v1/admin/groups",
    { signal },
  );
  return data.items;
}

export async function createAdminGroup(
  name: string,
  signal?: AbortSignal,
): Promise<AdminGroup> {
  return fetchJson<AdminGroup>("/v1/admin/groups", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
    signal,
  });
}

export async function listAdminApplications(
  signal?: AbortSignal,
): Promise<AdminApplication[]> {
  const data = await fetchJson<AdminListResponse<AdminApplication>>(
    "/v1/admin/applications",
    { signal },
  );
  return data.items;
}

export async function listAdminKeys(
  signal?: AbortSignal,
): Promise<AdminKeyInfo[]> {
  const data = await fetchJson<AdminListResponse<AdminKeyInfo>>(
    "/v1/admin/keys",
    { signal },
  );
  return data.items;
}

export async function setAdminKeyGroups(
  keyId: string,
  groupIds: string[],
  signal?: AbortSignal,
): Promise<AdminKeyInfo> {
  return fetchJson<AdminKeyInfo>(`/v1/admin/keys/${keyId}/groups`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ group_ids: groupIds }),
    signal,
  });
}

export async function createAdminKey(
  body: {
    app_name: string;
    group_ids: string[];
    scopes?: AdminScope[];
    rate_limit_per_minute?: number;
  },
  signal?: AbortSignal,
): Promise<AdminIssuedKey> {
  return fetchJson<AdminIssuedKey>("/v1/admin/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export async function revokeAdminKey(
  keyId: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await httpFetch(`/v1/admin/keys/${keyId}/revoke`, {
    method: "POST",
    signal,
  });
  if (!response.ok && response.status !== 204) {
    const body = await parseApiError(response);
    throw new HttpError(
      describeAdminHttpError(response.status, body),
      response.status,
      body ?? undefined,
    );
  }
}

export async function listAdminUsers(
  signal?: AbortSignal,
): Promise<AdminUser[]> {
  const data = await fetchJson<AdminListResponse<AdminUser>>(
    "/v1/admin/users",
    { signal },
  );
  return data.items;
}

export async function createAdminUser(
  body: { login: string; password: string; role: AdminUserRole },
  signal?: AbortSignal,
): Promise<AdminUser> {
  return fetchJson<AdminUser>("/v1/admin/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export async function resetAdminUserPassword(
  userId: string,
  newPassword: string,
  signal?: AbortSignal,
): Promise<void> {
  await fetchJson<{ status: string }>(
    `/v1/admin/users/${encodeURIComponent(userId)}/password`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_password: newPassword }),
      signal,
    },
  );
}

async function sendNoContent(
  path: string,
  method: "PUT" | "DELETE",
  signal?: AbortSignal,
): Promise<void> {
  const response = await httpFetch(path, { method, signal });
  if (!response.ok && response.status !== 204) {
    const body = await parseApiError(response);
    throw new HttpError(
      describeAdminHttpError(response.status, body),
      response.status,
      body ?? undefined,
    );
  }
}

const memberPath = (groupId: string, userId?: string) =>
  `/v1/admin/groups/${encodeURIComponent(groupId)}/members` +
  (userId === undefined ? "" : `/${encodeURIComponent(userId)}`);

export async function listAdminGroupMembers(
  groupId: string,
  signal?: AbortSignal,
): Promise<AdminUser[]> {
  const data = await fetchJson<AdminListResponse<AdminUser>>(
    memberPath(groupId),
    { signal },
  );
  return data.items;
}

export function addAdminGroupMember(
  groupId: string,
  userId: string,
  signal?: AbortSignal,
): Promise<void> {
  return sendNoContent(memberPath(groupId, userId), "PUT", signal);
}

export function removeAdminGroupMember(
  groupId: string,
  userId: string,
  signal?: AbortSignal,
): Promise<void> {
  return sendNoContent(memberPath(groupId, userId), "DELETE", signal);
}

export async function listAdminPrompts(
  signal?: AbortSignal,
): Promise<AdminPrompt[]> {
  const data = await fetchJson<AdminListResponse<AdminPrompt>>(
    "/v1/admin/prompts",
    { signal },
  );
  return data.items;
}

export async function putAdminPrompt(
  name: string,
  body: string,
  signal?: AbortSignal,
): Promise<AdminPrompt> {
  return fetchJson<AdminPrompt>(`/v1/admin/prompts/${name}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
    signal,
  });
}

export async function resetAdminPrompt(
  name: string,
  signal?: AbortSignal,
): Promise<void> {
  const response = await httpFetch(`/v1/admin/prompts/${name}`, {
    method: "DELETE",
    signal,
  });
  if (!response.ok && response.status !== 204) {
    const body = await parseApiError(response);
    throw new HttpError(
      describeAdminHttpError(response.status, body),
      response.status,
      body ?? undefined,
    );
  }
}

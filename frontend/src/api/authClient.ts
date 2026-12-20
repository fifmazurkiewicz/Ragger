import {
  httpFetch,
  HttpError,
  parseApiError,
  type HttpRequestInit,
} from "./http";
import type { ApiError } from "./types";

/** Kontrakt AUTH-02: sesja w cookie (`ragger_session`), konta użytkowników. */
export type AuthGroupBrief = {
  group_id: string;
  name: string;
};

export type AuthUser = {
  login: string;
  user_id?: string;
  role?: string;
  display_name?: string;
  groups?: AuthGroupBrief[];
  access?: "full";
};

export type AuthErrorContext = "login" | "me" | "logout" | "change_password";

const JSON_HEADERS = { "Content-Type": "application/json" } as const;

export function describeAuthHttpError(
  status: number,
  context: AuthErrorContext,
  body?: ApiError | null,
): string {
  const detail = body?.detail ?? body?.error;
  switch (status) {
    case 404:
    case 405:
      return "Konta użytkowników (/v1/auth) nie są jeszcze dostępne na backendzie (AUTH-02).";
    case 401:
      if (context === "login") return "Nieprawidłowy login lub hasło.";
      if (context === "change_password") {
        return detail ?? "Aktualne hasło jest nieprawidłowe lub sesja wygasła.";
      }
      return detail ?? "Sesja wygasła — zaloguj się ponownie.";
    case 403:
      if (context === "change_password") {
        return "Aktualne hasło jest nieprawidłowe.";
      }
      return detail ?? "Brak uprawnień.";
    case 400:
    case 422:
      return detail ?? "Nieprawidłowe dane formularza.";
    case 429:
      return "Zbyt wiele prób — spróbuj ponownie za chwilę.";
    case 503:
      return detail ?? "Usługa logowania tymczasowo niedostępna.";
    default:
      return detail ?? `HTTP ${status}`;
  }
}

function toAuthUser(data: unknown): AuthUser {
  const root = (data ?? {}) as Record<string, unknown>;
  const raw = (
    root.user && typeof root.user === "object" ? root.user : root
  ) as Record<string, unknown>;
  const login = raw.login ?? raw.username;
  if (typeof login !== "string" || !login) {
    throw new Error("Nieprawidłowa odpowiedź /v1/auth: brak loginu.");
  }
  const str = (v: unknown) => (typeof v === "string" ? v : undefined);
  const groupsRaw = raw.groups;
  const groups: AuthGroupBrief[] | undefined = Array.isArray(groupsRaw)
    ? groupsRaw
        .map((item) => {
          if (!item || typeof item !== "object") return null;
          const row = item as Record<string, unknown>;
          const group_id = str(row.group_id);
          const name = str(row.name);
          if (!group_id || !name) return null;
          return { group_id, name };
        })
        .filter((g): g is AuthGroupBrief => g !== null)
    : undefined;

  return {
    login,
    user_id: str(raw.user_id) ?? str(raw.id),
    role: str(raw.role),
    display_name: str(raw.display_name),
    groups,
    access: raw.access === "full" ? "full" : undefined,
  };
}

async function authFetch(
  url: string,
  context: AuthErrorContext,
  init: HttpRequestInit,
): Promise<Response> {
  const response = await httpFetch(url, { credentials: "include", ...init });
  if (!response.ok) {
    const body = await parseApiError(response);
    throw new HttpError(
      describeAuthHttpError(response.status, context, body),
      response.status,
      body ?? undefined,
    );
  }
  return response;
}

export async function authLogin(
  login: string,
  password: string,
  signal?: AbortSignal,
): Promise<AuthUser> {
  const response = await authFetch("/v1/auth/login", "login", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ login, password }),
    signal,
  });
  return toAuthUser(await response.json());
}

export async function authLogout(signal?: AbortSignal): Promise<void> {
  await authFetch("/v1/auth/logout", "logout", { method: "POST", signal });
}

/** `null` gdy brak sesji (401). */
export async function fetchMe(signal?: AbortSignal): Promise<AuthUser | null> {
  try {
    const response = await authFetch("/v1/auth/me", "me", { signal });
    return toAuthUser(await response.json());
  } catch (error) {
    if (error instanceof HttpError && error.status === 401) return null;
    throw error;
  }
}

export async function authChangePassword(
  currentPassword: string,
  newPassword: string,
  signal?: AbortSignal,
): Promise<void> {
  await authFetch("/v1/auth/change-password", "change_password", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
    signal,
  });
}

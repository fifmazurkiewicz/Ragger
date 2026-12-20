import { useCallback, useEffect, useRef, useState } from "react";
import {
  authChangePassword,
  authLogin,
  authLogout,
  fetchMe,
  type AuthUser,
} from "../../api/authClient";
import {
  AUTH_SESSION_CHANGED_EVENT,
  HttpError,
  SESSION_EXPIRED_EVENT,
} from "../../api/http";

export type AuthSessionStatus =
  "checking" | "anonymous" | "authenticated" | "unavailable";

export type AuthSession = {
  status: AuthSessionStatus;
  user: AuthUser | null;
  busy: boolean;
  error: string | null;
  login: (login: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  changePassword: (current: string, next: string) => Promise<void>;
};

function messageOf(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

export function useAuthSession(): AuthSession {
  const [status, setStatus] = useState<AuthSessionStatus>("checking");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    let controller = new AbortController();
    const check = () => {
      controller.abort();
      controller = new AbortController();
      const activeController = controller;
      setStatus("checking");
      fetchMe(activeController.signal)
        .then((me) => {
          if (activeController.signal.aborted) return;
          setUser(me);
          setStatus(me ? "authenticated" : "anonymous");
        })
        .catch((e: unknown) => {
          if (activeController.signal.aborted) return;
          setStatus("unavailable");
          setError(messageOf(e, "Nie udało się sprawdzić sesji."));
        });
    };
    window.addEventListener(AUTH_SESSION_CHANGED_EVENT, check);
    check();
    return () => {
      aliveRef.current = false;
      controller.abort();
      window.removeEventListener(AUTH_SESSION_CHANGED_EVENT, check);
    };
  }, []);

  useEffect(() => {
    const expire = () => {
      setUser(null);
      setStatus("anonymous");
      setError("Sesja wygasła — zaloguj się ponownie.");
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, expire);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, expire);
  }, []);

  const login = useCallback(async (loginName: string, password: string) => {
    setBusy(true);
    setError(null);
    try {
      const me = await authLogin(loginName, password);
      if (!aliveRef.current) return;
      setUser(me);
      setStatus("authenticated");
    } catch (e) {
      if (aliveRef.current)
        setError(messageOf(e, "Logowanie nie powiodło się."));
    } finally {
      if (aliveRef.current) setBusy(false);
    }
  }, []);

  const logout = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      await authLogout();
      if (!aliveRef.current) return;
      setUser(null);
      setStatus("anonymous");
    } catch (e) {
      if (aliveRef.current)
        setError(messageOf(e, "Wylogowanie nie powiodło się."));
    } finally {
      if (aliveRef.current) setBusy(false);
    }
  }, []);

  /** Rzuca Error z komunikatem dla UI; 401 oznacza wygasłą sesję tylko gdy `/me` też zwraca 401. */
  const changePassword = useCallback(
    async (current: string, next: string) => {
      try {
        await authChangePassword(current, next);
      } catch (e) {
        if (e instanceof HttpError && e.status === 401) {
          const me = await fetchMe().catch(() => user);
          if (aliveRef.current && !me) {
            setUser(null);
            setStatus("anonymous");
          }
        }
        throw e;
      }
    },
    [user],
  );

  return { status, user, busy, error, login, logout, changePassword };
}

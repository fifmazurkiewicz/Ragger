import { useCallback, useEffect, useRef, useState } from "react";
import {
  createAdminGroup,
  createAdminKey,
  describeAdminHttpError,
  listAdminApplications,
  listAdminGroups,
  listAdminKeys,
  setAdminKeyGroups,
} from "../../api/adminClient";
import { HttpError } from "../../api/http";
import type {
  AdminApplication,
  AdminGroup,
  AdminIssuedKey,
  AdminKeyInfo,
} from "../../api/adminTypes";

export function useAdminWorkspace() {
  const abortRef = useRef<AbortController | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [groups, setGroups] = useState<AdminGroup[]>([]);
  const [applications, setApplications] = useState<AdminApplication[]>([]);
  const [keys, setKeys] = useState<AdminKeyInfo[]>([]);
  const [selectedApp, setSelectedApp] = useState<string | null>(null);
  const [draftGroupIds, setDraftGroupIds] = useState<string[]>([]);
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [newGroupName, setNewGroupName] = useState("");
  const [newAppName, setNewAppName] = useState("");
  const [issuedKey, setIssuedKey] = useState<AdminIssuedKey | null>(null);

  const refresh = useCallback(async () => {
    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    setLoading(true);
    setError(null);
    try {
      const [g, apps, k] = await Promise.all([
        listAdminGroups(ac.signal),
        listAdminApplications(ac.signal),
        listAdminKeys(ac.signal),
      ]);
      if (ac.signal.aborted) return;
      setGroups(g);
      setApplications(apps);
      setKeys(k);
    } catch (err) {
      if (ac.signal.aborted) return;
      if (err instanceof HttpError) {
        setError(describeAdminHttpError(err.status, err.body));
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Nie udało się wczytać danych admin.");
      }
    } finally {
      if (!ac.signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Odroczone do microtaska: refresh() ustawia stan synchronicznie na starcie.
    queueMicrotask(() => void refresh());
    return () => abortRef.current?.abort();
  }, [refresh]);

  const activeKeysForApp = useCallback(
    (appName: string) =>
      keys.filter((k) => k.app_name === appName && k.revoked_at == null),
    [keys],
  );

  const selectApplication = useCallback(
    (appName: string) => {
      setSelectedApp(appName);
      setSaveMessage(null);
      setIssuedKey(null);
      const app = applications.find((a) => a.app_name === appName);
      const ids = app?.groups.map((g) => g.group_id) ?? [];
      setDraftGroupIds([...new Set(ids)]);
    },
    [applications],
  );

  const toggleDraftGroup = useCallback((groupId: string, checked: boolean) => {
    setDraftGroupIds((prev) => {
      const next = new Set(prev);
      if (checked) next.add(groupId);
      else next.delete(groupId);
      return [...next].sort();
    });
  }, []);

  const saveApplicationGroups = useCallback(async () => {
    if (!selectedApp) return;
    if (draftGroupIds.length === 0) {
      setSaveMessage(
        "Aplikacja musi mieć co najmniej jedną grupę (fail-closed).",
      );
      return;
    }
    const active = activeKeysForApp(selectedApp);
    setSaveBusy(true);
    setSaveMessage(null);
    setIssuedKey(null);
    try {
      if (active.length === 0) {
        const issued = await createAdminKey({
          app_name: selectedApp,
          group_ids: draftGroupIds,
          scopes: ["read"],
        });
        setIssuedKey(issued);
        setSaveMessage(
          "Brak aktywnych kluczy — utworzono nowy klucz. Skopiuj go teraz; nie pojawi się ponownie.",
        );
      } else {
        await Promise.all(
          active.map((k) => setAdminKeyGroups(k.key_id, draftGroupIds)),
        );
        setSaveMessage(
          `Zaktualizowano grupy na ${active.length} aktywn${active.length === 1 ? "ym" : "ych"} klucz${active.length === 1 ? "u" : "ach"}.`,
        );
      }
      await refresh();
      selectApplication(selectedApp);
    } catch (err) {
      const msg =
        err instanceof HttpError
          ? describeAdminHttpError(err.status, err.body)
          : err instanceof Error
            ? err.message
            : "Zapis nie powiódł się.";
      setSaveMessage(msg);
    } finally {
      setSaveBusy(false);
    }
  }, [
    activeKeysForApp,
    draftGroupIds,
    refresh,
    selectApplication,
    selectedApp,
  ]);

  const addGroup = useCallback(async () => {
    const name = newGroupName.trim();
    if (!name) return;
    setSaveBusy(true);
    setSaveMessage(null);
    try {
      await createAdminGroup(name);
      setNewGroupName("");
      await refresh();
      setSaveMessage(`Utworzono grupę „${name}".`);
    } catch (err) {
      setSaveMessage(
        err instanceof HttpError
          ? describeAdminHttpError(err.status, err.body)
          : "Nie udało się utworzyć grupy.",
      );
    } finally {
      setSaveBusy(false);
    }
  }, [newGroupName, refresh]);

  const bootstrapApplication = useCallback(async () => {
    const app = newAppName.trim();
    if (!app || draftGroupIds.length === 0) {
      setSaveMessage("Podaj nazwę aplikacji i co najmniej jedną grupę.");
      return;
    }
    setSaveBusy(true);
    setSaveMessage(null);
    setIssuedKey(null);
    try {
      const issued = await createAdminKey({
        app_name: app,
        group_ids: draftGroupIds,
        scopes: ["read"],
      });
      setIssuedKey(issued);
      setNewAppName("");
      await refresh();
      selectApplication(app);
      setSaveMessage("Aplikacja i pierwszy klucz utworzone.");
    } catch (err) {
      setSaveMessage(
        err instanceof HttpError
          ? describeAdminHttpError(err.status, err.body)
          : "Nie udało się utworzyć aplikacji.",
      );
    } finally {
      setSaveBusy(false);
    }
  }, [draftGroupIds, newAppName, refresh, selectApplication]);

  return {
    loading,
    error,
    groups,
    applications,
    keys,
    selectedApp,
    draftGroupIds,
    saveBusy,
    saveMessage,
    newGroupName,
    setNewGroupName,
    newAppName,
    setNewAppName,
    issuedKey,
    refresh,
    selectApplication,
    toggleDraftGroup,
    saveApplicationGroups,
    addGroup,
    bootstrapApplication,
    activeKeysForApp,
  };
}

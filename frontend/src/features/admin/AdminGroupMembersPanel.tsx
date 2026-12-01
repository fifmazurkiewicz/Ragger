import { useCallback, useEffect, useId, useState } from "react";
import {
  addAdminGroupMember,
  describeAdminHttpError,
  listAdminGroupMembers,
  listAdminUsers,
  removeAdminGroupMember,
} from "../../api/adminClient";
import type { AdminGroup, AdminUser } from "../../api/adminTypes";
import { HttpError } from "../../api/http";

type Props = {
  enabled: boolean;
  groups: AdminGroup[];
};

function errorText(err: unknown, fallback: string): string {
  if (err instanceof HttpError) {
    return describeAdminHttpError(err.status, err.body);
  }
  return err instanceof Error ? err.message : fallback;
}

export function AdminGroupMembersPanel({ enabled, groups }: Props) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [members, setMembers] = useState<AdminUser[]>([]);
  const [groupId, setGroupId] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const groupSelectId = useId();
  const userSelectId = useId();

  const refreshMembers = useCallback(async (id: string) => {
    if (!id) {
      setMembers([]);
      return;
    }
    try {
      setMembers(await listAdminGroupMembers(id));
    } catch (err) {
      setError(errorText(err, "Nie udało się wczytać członków grupy."));
    }
  }, []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    void listAdminUsers()
      .then((items) => {
        if (!cancelled) setUsers(items);
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setError(errorText(err, "Nie udało się wczytać użytkowników."));
      });
    return () => {
      cancelled = true;
    };
  }, [enabled]);

  if (!enabled) return null;

  const selectGroup = (id: string) => {
    setGroupId(id);
    setCandidateId("");
    setError(null);
    setMessage(null);
    setMembers([]);
    void refreshMembers(id);
  };

  const mutate = async (action: () => Promise<void>, done: string) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await action();
      setMessage(done);
      setCandidateId("");
      await refreshMembers(groupId);
    } catch (err) {
      setError(errorText(err, "Nie udało się zapisać zmiany."));
    } finally {
      setBusy(false);
    }
  };

  const memberIds = new Set(members.map((m) => m.id));
  const candidates = users.filter((u) => !memberIds.has(u.id));
  const groupName = groups.find((g) => g.group_id === groupId)?.name ?? groupId;

  return (
    <section
      aria-labelledby="admin-members-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="admin-members-heading" className="text-lg font-medium">
        Członkowie grup
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">
          GET /v1/admin/groups/&#123;id&#125;/members
        </code>
        ,{" "}
        <code className="text-xs">
          PUT/DELETE …/members/&#123;user_id&#125;
        </code>{" "}
        (AUTH-05).
      </p>

      {error ? (
        <p
          className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950"
          role="alert"
        >
          {error}
        </p>
      ) : null}
      {message ? (
        <p
          className="mt-4 text-sm text-emerald-800"
          role="status"
          aria-live="polite"
        >
          {message}
        </p>
      ) : null}

      <div className="mt-4 flex max-w-md flex-col gap-1">
        <label htmlFor={groupSelectId} className="text-sm font-medium">
          Grupa
        </label>
        <select
          id={groupSelectId}
          className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
          value={groupId}
          disabled={busy}
          onChange={(e) => selectGroup(e.target.value)}
        >
          <option value="">— wybierz grupę —</option>
          {groups.map((g) => (
            <option key={g.group_id} value={g.group_id}>
              {g.name}
            </option>
          ))}
        </select>
      </div>

      {groupId ? (
        <>
          {members.length === 0 ? (
            <p className="mt-4 text-sm text-slate-600" role="status">
              Brak członków w grupie „{groupName}”.
            </p>
          ) : (
            <ul
              aria-label={`Członkowie: ${groupName}`}
              className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200"
            >
              {members.map((m) => (
                <li
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
                >
                  <span className="font-medium">{m.login}</span>
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
                    disabled={busy}
                    aria-label={`Usuń z grupy: ${m.login}`}
                    onClick={() =>
                      void mutate(
                        () => removeAdminGroupMember(groupId, m.id),
                        `Usunięto „${m.login}” z grupy „${groupName}”.`,
                      )
                    }
                  >
                    Usuń
                  </button>
                </li>
              ))}
            </ul>
          )}

          <form
            aria-label="Dodaj członka"
            className="mt-4 flex max-w-md flex-col gap-2 sm:flex-row sm:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              const user = candidates.find((u) => u.id === candidateId);
              if (user)
                void mutate(
                  () => addAdminGroupMember(groupId, user.id),
                  `Dodano „${user.login}” do grupy „${groupName}”.`,
                );
            }}
          >
            <div className="flex flex-1 flex-col gap-1">
              <label htmlFor={userSelectId} className="text-sm font-medium">
                Użytkownik
              </label>
              <select
                id={userSelectId}
                className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
                value={candidateId}
                disabled={busy}
                onChange={(e) => setCandidateId(e.target.value)}
              >
                <option value="">— wybierz użytkownika —</option>
                {candidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.login}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
              disabled={busy || !candidateId}
            >
              Dodaj do grupy
            </button>
          </form>
        </>
      ) : null}
    </section>
  );
}

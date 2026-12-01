import { useEffect, useId, useState } from "react";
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

function isAbort(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

export function AdminGroupMembersPanel({ enabled, groups }: Props) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [members, setMembers] = useState<AdminUser[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");
  const [pickedUserId, setPickedUserId] = useState("");
  const [reloadTick, setReloadTick] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const groupSelectId = useId();
  const userSelectId = useId();

  const group =
    groups.find((g) => g.group_id === selectedGroupId) ?? groups[0] ?? null;
  const groupId = group?.group_id ?? "";

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    listAdminUsers(controller.signal)
      .then(setUsers)
      .catch((err: unknown) => {
        if (!isAbort(err)) {
          setError(errorText(err, "Nie udało się wczytać użytkowników."));
        }
      });
    return () => controller.abort();
  }, [enabled]);

  useEffect(() => {
    if (!enabled || !groupId) return;
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch start
    setLoading(true);
    listAdminGroupMembers(groupId, controller.signal)
      .then((items) => {
        setMembers(items);
        setError(null);
      })
      .catch((err: unknown) => {
        if (isAbort(err)) return;
        setMembers([]);
        setError(errorText(err, "Nie udało się wczytać członków grupy."));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [enabled, groupId, reloadTick]);

  if (!enabled) return null;

  const memberIds = new Set(members.map((m) => m.id));
  const candidates = users.filter((u) => !memberIds.has(u.id));
  const pickedId = candidates.some((u) => u.id === pickedUserId)
    ? pickedUserId
    : "";

  const mutate = async (
    action: () => Promise<void>,
    success: string,
    failure: string,
  ) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await action();
      setMessage(success);
      setPickedUserId("");
      setReloadTick((n) => n + 1);
    } catch (err) {
      setError(errorText(err, failure));
    } finally {
      setBusy(false);
    }
  };

  const addMember = () => {
    const user = candidates.find((u) => u.id === pickedId);
    if (!group || !user) return;
    return mutate(
      () => addAdminGroupMember(group.group_id, user.id),
      `Dodano „${user.login}” do grupy „${group.name}”.`,
      "Nie udało się dodać użytkownika do grupy.",
    );
  };

  const removeMember = (user: AdminUser) => {
    if (!group) return;
    return mutate(
      () => removeAdminGroupMember(group.group_id, user.id),
      `Usunięto „${user.login}” z grupy „${group.name}”.`,
      "Nie udało się usunąć użytkownika z grupy.",
    );
  };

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
          PUT/DELETE /v1/admin/groups/&#123;id&#125;/members/&#123;user_id&#125;
        </code>{" "}
        (AUTH-05). Członkostwo daje użytkownikowi dostęp do dokumentów grupy.
      </p>

      {!group ? (
        <p className="mt-4 text-sm text-slate-600">
          Najpierw utwórz grupę w sekcji „Nowa grupa”.
        </p>
      ) : (
        <>
          <div className="mt-4 flex max-w-md flex-col gap-1">
            <label htmlFor={groupSelectId} className="text-sm font-medium">
              Grupa
            </label>
            <select
              id={groupSelectId}
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
              value={group.group_id}
              disabled={busy}
              onChange={(e) => {
                setSelectedGroupId(e.target.value);
                setPickedUserId("");
                setMessage(null);
              }}
            >
              {groups.map((g) => (
                <option key={g.group_id} value={g.group_id}>
                  {g.name}
                </option>
              ))}
            </select>
          </div>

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

          {loading ? (
            <p className="mt-4 text-sm text-slate-600" role="status">
              Wczytywanie członków…
            </p>
          ) : members.length === 0 ? (
            error ? null : (
              <p className="mt-4 text-sm text-slate-600">
                Brak członków w tej grupie.
              </p>
            )
          ) : (
            <ul
              aria-label="Członkowie grupy"
              className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200"
            >
              {members.map((m) => (
                <li
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
                >
                  <span>
                    <span className="font-medium">{m.login}</span>{" "}
                    <span className="text-xs text-slate-500">
                      {m.role === "admin" ? "administrator" : "użytkownik"}
                    </span>
                  </span>
                  <button
                    type="button"
                    className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
                    disabled={busy}
                    aria-label={`Usuń z grupy: ${m.login}`}
                    onClick={() => void removeMember(m)}
                  >
                    Usuń
                  </button>
                </li>
              ))}
            </ul>
          )}

          <form
            aria-label="Dodaj członka"
            className="mt-6 flex max-w-md flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (pickedId && !busy) void addMember();
            }}
          >
            <div className="flex flex-col gap-1">
              <label htmlFor={userSelectId} className="text-sm font-medium">
                Użytkownik do dodania
              </label>
              <select
                id={userSelectId}
                className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
                value={pickedId}
                disabled={busy || candidates.length === 0}
                onChange={(e) => setPickedUserId(e.target.value)}
              >
                <option value="">— wybierz —</option>
                {candidates.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.login}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              className="min-h-11 self-start rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
              disabled={busy || !pickedId}
            >
              {busy ? "Zapisywanie…" : "Dodaj do grupy"}
            </button>
          </form>
        </>
      )}
    </section>
  );
}

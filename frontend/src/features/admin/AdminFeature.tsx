import { useId } from "react";
import { AdminGroupMembersPanel } from "./AdminGroupMembersPanel";
import { AdminKeysPanel } from "./AdminKeysPanel";
import { AdminLoginPanel } from "./AdminLoginPanel";
import { AdminPromptsPanel } from "./AdminPromptsPanel";
import { AdminUsersPanel } from "./AdminUsersPanel";
import { useAdminWorkspace } from "./useAdminWorkspace";

export function AdminFeature() {
  const ws = useAdminWorkspace();
  const newGroupId = useId();
  const newAppId = useId();

  if (ws.sessionState === "checking" || ws.loading) {
    return (
      <p className="text-sm text-slate-600" role="status">
        Sprawdzanie sesji administratora…
      </p>
    );
  }

  if (ws.sessionState === "login_required") {
    return (
      <AdminLoginPanel
        busy={ws.loginBusy}
        error={ws.loginError}
        onSubmit={(login, password) => void ws.submitLogin(login, password)}
      />
    );
  }

  if (ws.sessionState === "unavailable" && ws.error) {
    return (
      <p
        className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950"
        role="alert"
      >
        {ws.error}
      </p>
    );
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600" role="status">
          Zalogowano jako administrator (sesja w cookie).
        </p>
        <button
          type="button"
          className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium hover:bg-slate-50"
          disabled={ws.saveBusy}
          onClick={() => void ws.logout()}
        >
          Wyloguj
        </button>
      </div>
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-medium">Aplikacje i grupy ACL</h2>
        <p className="mt-1 text-sm text-slate-600">
          Kontrakt <code className="text-xs">GET /v1/admin/applications</code>,{" "}
          <code className="text-xs">
            PUT /v1/admin/keys/&#123;id&#125;/groups
          </code>{" "}
          (D-12, PR #12/#17). Zapis aktualizuje wszystkie aktywne klucze danej
          aplikacji.
        </p>
        {ws.loading ? (
          <p className="mt-4 text-sm text-slate-600" role="status">
            Wczytywanie…
          </p>
        ) : null}
        {ws.error ? (
          <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">
            {ws.error}
          </p>
        ) : null}
        {!ws.loading && !ws.error ? (
          <div className="mt-4 grid gap-6 lg:grid-cols-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-800">
                Aplikacje
              </h3>
              <ul className="mt-2 divide-y divide-slate-100 rounded-lg border border-slate-200">
                {ws.applications.length === 0 ? (
                  <li className="px-3 py-2 text-sm text-slate-600">
                    Brak aplikacji — utwórz pierwszą poniżej.
                  </li>
                ) : (
                  ws.applications.map((app) => (
                    <li key={app.app_name}>
                      <button
                        type="button"
                        className={`flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left text-sm hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-slate-800 ${
                          ws.selectedApp === app.app_name
                            ? "bg-slate-50 font-medium"
                            : ""
                        }`}
                        onClick={() => ws.selectApplication(app.app_name)}
                        aria-pressed={ws.selectedApp === app.app_name}
                      >
                        <span>{app.app_name}</span>
                        <span className="text-xs text-slate-500">
                          {app.groups.map((g) => g.name).join(", ") ||
                            "brak grup"}
                          {" · "}
                          {app.active_keys} aktyw
                          {app.active_keys === 1 ? "ny" : "ne"} klucz
                          {app.active_keys === 1 ? "" : "e"}
                        </span>
                      </button>
                    </li>
                  ))
                )}
              </ul>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-800">
                Grupy dla aplikacji
              </h3>
              {ws.selectedApp ? (
                <p className="mt-1 text-xs text-slate-600">
                  Wybrano: <strong>{ws.selectedApp}</strong>
                </p>
              ) : (
                <p className="mt-1 text-xs text-slate-600">
                  Wybierz aplikację z listy.
                </p>
              )}
              <fieldset
                className="mt-3 space-y-2 rounded-lg border border-slate-200 p-3"
                disabled={!ws.selectedApp || ws.saveBusy}
              >
                <legend className="sr-only">Przypisane grupy</legend>
                {ws.groups.map((g) => (
                  <label
                    key={g.group_id}
                    className="flex min-h-11 cursor-pointer items-center gap-2 text-sm"
                  >
                    <input
                      type="checkbox"
                      className="size-4 rounded border-slate-300"
                      checked={ws.draftGroupIds.includes(g.group_id)}
                      onChange={(e) =>
                        ws.toggleDraftGroup(g.group_id, e.target.checked)
                      }
                    />
                    <span>
                      {g.name}{" "}
                      <span className="text-xs text-slate-500">
                        ({g.group_id})
                      </span>
                    </span>
                  </label>
                ))}
                {ws.groups.length === 0 ? (
                  <p className="text-sm text-slate-600">
                    Najpierw utwórz grupę w sekcji poniżej.
                  </p>
                ) : null}
              </fieldset>
              <button
                type="button"
                className="mt-3 min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
                disabled={
                  !ws.selectedApp ||
                  ws.saveBusy ||
                  ws.draftGroupIds.length === 0
                }
                onClick={() => void ws.saveApplicationGroups()}
              >
                {ws.saveBusy ? "Zapisywanie…" : "Zapisz grupy aplikacji"}
              </button>
            </div>
          </div>
        ) : null}
        {ws.saveMessage ? (
          <p
            className="mt-4 text-sm text-slate-700"
            role="status"
            aria-live="polite"
          >
            {ws.saveMessage}
          </p>
        ) : null}
        {ws.issuedKey ? (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm">
            <p className="font-medium text-emerald-950">Nowy klucz (skopiuj)</p>
            <code className="mt-1 block break-all text-xs">
              {ws.issuedKey.key}
            </code>
            <p className="mt-1 text-xs text-emerald-900">
              key_id: {ws.issuedKey.key_id}
            </p>
          </div>
        ) : null}
      </section>

      <AdminKeysPanel
        keys={ws.keys}
        groups={ws.groups}
        revokeBusyKeyId={ws.revokeBusyKeyId}
        onRevoke={(keyId, appName) => void ws.revokeKey(keyId, appName)}
      />

      <AdminPromptsPanel enabled={ws.sessionState === "authenticated"} />

      <AdminUsersPanel enabled={ws.sessionState === "authenticated"} />

      <AdminGroupMembersPanel
        enabled={ws.sessionState === "authenticated"}
        groups={ws.groups}
      />

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-medium">Nowa grupa</h2>
        <p className="mt-1 text-sm text-slate-600">
          <code className="text-xs">POST /v1/admin/groups</code>
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex flex-1 flex-col gap-1">
            <label htmlFor={newGroupId} className="text-sm font-medium">
              Nazwa grupy
            </label>
            <input
              id={newGroupId}
              type="text"
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
              value={ws.newGroupName}
              onChange={(e) => ws.setNewGroupName(e.target.value)}
              autoComplete="off"
            />
          </div>
          <button
            type="button"
            className="min-h-11 rounded-lg border border-slate-300 px-4 text-sm font-medium"
            disabled={ws.saveBusy || !ws.newGroupName.trim()}
            onClick={() => void ws.addGroup()}
          >
            Utwórz grupę
          </button>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-medium">Nowa aplikacja</h2>
        <p className="mt-1 text-sm text-slate-600">
          Tworzy pierwszy klucz (
          <code className="text-xs">POST /v1/admin/keys</code>) z wybranymi
          grupami.
        </p>
        <div className="mt-3 flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <label htmlFor={newAppId} className="text-sm font-medium">
              Nazwa aplikacji
            </label>
            <input
              id={newAppId}
              type="text"
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm"
              value={ws.newAppName}
              onChange={(e) => ws.setNewAppName(e.target.value)}
              autoComplete="off"
            />
          </div>
          <fieldset className="space-y-2 rounded-lg border border-slate-200 p-3">
            <legend className="text-sm font-medium">Grupy startowe</legend>
            {ws.groups.map((g) => (
              <label
                key={`new-${g.group_id}`}
                className="flex min-h-11 items-center gap-2 text-sm"
              >
                <input
                  type="checkbox"
                  className="size-4 rounded border-slate-300"
                  checked={ws.draftGroupIds.includes(g.group_id)}
                  onChange={(e) =>
                    ws.toggleDraftGroup(g.group_id, e.target.checked)
                  }
                />
                {g.name}
              </label>
            ))}
          </fieldset>
          <button
            type="button"
            className="min-h-11 self-start rounded-lg bg-slate-900 px-4 text-sm font-medium text-white disabled:opacity-50"
            disabled={
              ws.saveBusy ||
              !ws.newAppName.trim() ||
              ws.draftGroupIds.length === 0
            }
            onClick={() => void ws.bootstrapApplication()}
          >
            Utwórz aplikację i klucz
          </button>
        </div>
      </section>
    </div>
  );
}

import type { AdminGroup, AdminKeyInfo } from "../../api/adminTypes";
import { formatCatalogDate } from "../documents/catalogLabels";
import { formatAdminScopes, isAdminKeyActive } from "./adminKeyLabels";

export function AdminKeysPanel({
  keys,
  groups,
  revokeBusyKeyId,
  onRevoke,
}: {
  keys: AdminKeyInfo[];
  groups: AdminGroup[];
  revokeBusyKeyId: string | null;
  onRevoke: (keyId: string, appName: string) => void;
}) {
  const groupName = (id: string) =>
    groups.find((g) => g.group_id === id)?.name ?? id;

  return (
    <section
      aria-labelledby="admin-keys-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="admin-keys-heading" className="text-lg font-medium">
        Klucze API
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        Wycinek UI-04: <code className="text-xs">GET /v1/admin/keys</code>,{" "}
        <code className="text-xs">POST …/revoke</code> z potwierdzeniem. Pełny
        klucz widać tylko przy tworzeniu/rotacji (kontrakt AUTH-06).
      </p>
      {keys.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500" role="status">
          Brak kluczy — utwórz aplikację poniżej.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-600">
              <tr>
                <th scope="col" className="py-2 pr-3 font-medium">
                  key_id
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Aplikacja
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Scope
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Grupy
                </th>
                <th scope="col" className="py-2 pr-3 font-medium">
                  Status
                </th>
                <th scope="col" className="py-2 font-medium">
                  Akcje
                </th>
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => {
                const active = isAdminKeyActive(key.revoked_at);
                const busy = revokeBusyKeyId === key.key_id;
                return (
                  <tr
                    key={key.key_id}
                    className="border-b border-slate-100 align-top"
                  >
                    <td className="py-3 pr-3 font-mono text-xs text-slate-800">
                      {key.key_id}
                    </td>
                    <td className="py-3 pr-3 text-slate-900">{key.app_name}</td>
                    <td className="py-3 pr-3 text-slate-600">
                      {formatAdminScopes(key.scopes)}
                    </td>
                    <td className="py-3 pr-3 text-slate-600">
                      {key.group_ids.map(groupName).join(", ") || "—"}
                    </td>
                    <td className="py-3 pr-3">
                      {active ? (
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800">
                          Aktywny
                        </span>
                      ) : (
                        <span
                          className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
                          title={
                            key.revoked_at
                              ? formatCatalogDate(key.revoked_at)
                              : undefined
                          }
                        >
                          Unieważniony
                        </span>
                      )}
                    </td>
                    <td className="py-3">
                      {active ? (
                        <button
                          type="button"
                          className="min-h-11 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-sm font-medium text-red-900 hover:bg-red-100 disabled:opacity-50"
                          disabled={busy}
                          onClick={() => onRevoke(key.key_id, key.app_name)}
                        >
                          {busy ? "Unieważnianie…" : "Unieważnij"}
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

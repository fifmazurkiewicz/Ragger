import type { CatalogDocument } from "../../api/types";

/** Zakres prywatnego katalogu użytkownika w `group_ids` (backend `ragger/auth/acl.py`). */
const PERSONAL_GROUP_PREFIX = "user:";

/** Etykieta miejsca dokumentu w katalogu (właściciel prywatny vs grupa). */
export function documentPlacementLabel(
  doc: Pick<CatalogDocument, "owner_id" | "group_ids">,
  groupNames?: Record<string, string>,
): string {
  const shared = doc.group_ids.filter(
    (id) => !id.startsWith(PERSONAL_GROUP_PREFIX),
  );
  if (shared.length > 0) {
    const labels = shared.map((id) => groupNames?.[id] ?? id);
    return labels.length === 1
      ? `Grupa: ${labels[0]}`
      : `Grupy: ${labels.join(", ")}`;
  }
  return "Mój katalog";
}

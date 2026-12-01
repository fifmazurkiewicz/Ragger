import type { CatalogDocument } from "../../api/types";

/** Etykieta miejsca dokumentu w katalogu (właściciel prywatny vs grupa). */
export function documentPlacementLabel(
  doc: Pick<CatalogDocument, "owner_id" | "group_ids">,
  groupNames?: Record<string, string>,
): string {
  if (doc.group_ids.length > 0) {
    const labels = doc.group_ids.map((id) => groupNames?.[id] ?? id);
    return labels.length === 1
      ? `Grupa: ${labels[0]}`
      : `Grupy: ${labels.join(", ")}`;
  }
  return "Mój katalog";
}

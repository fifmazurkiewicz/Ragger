/** Filtr listy katalogu (`docs/ingest-api.md`, parametr `target` na GET /v1/documents). */
export type CatalogListTarget = "all" | "my" | "group";

export function catalogListTargetQuery(
  target: CatalogListTarget,
): "my" | "group" | undefined {
  if (target === "all") return undefined;
  return target;
}

/** Po uploadzie — pokaż listę zgodną z miejscem docelowym pliku. */
export function catalogListTargetAfterUpload(
  uploadKind: "private" | "group",
): CatalogListTarget {
  return uploadKind === "private" ? "my" : "group";
}

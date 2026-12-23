/** Miejsce dokumentu przy uploadzie (`docs/ingest-api.md`, pole multipart `target`). */
export type UploadTarget =
  { kind: "private" } | { kind: "group"; group_ids: [string] };

export type UploadGroupOption = {
  group_id: string;
  name: string;
};

export function serializeUploadTarget(target: UploadTarget): string {
  return JSON.stringify(target);
}

export function privateUploadTarget(): UploadTarget {
  return { kind: "private" };
}

export function groupUploadTarget(groupId: string): UploadTarget {
  return { kind: "group", group_ids: [groupId] };
}

export const GROUP_REQUIRED_MESSAGE =
  "Wybierz grupę dla dokumentu — dokument bez grupy nie jest przyjmowany.";

/** D-142: dokument musi mieć grupę; zwraca komunikat, gdy upload jest zablokowany. */
export function uploadBlockedReason(target: UploadTarget): string | null {
  if (target.kind === "group" && !target.group_ids[0]?.trim()) {
    return GROUP_REQUIRED_MESSAGE;
  }
  return null;
}

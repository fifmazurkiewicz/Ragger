/** Miejsce dokumentu przy uploadzie (`docs/ingest-api.md`, pole multipart `target`). */
export type UploadTarget =
  | { kind: "private" }
  | { kind: "group"; group_ids: [string] };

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
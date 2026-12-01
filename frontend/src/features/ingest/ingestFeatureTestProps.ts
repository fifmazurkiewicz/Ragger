import { vi } from "vitest";
import { privateUploadTarget } from "./uploadTarget";

/** Wspólne props dla testów IngestFeature (upload target FAZA 1). */
export const ingestFeatureTestExtras = {
  uploadTarget: privateUploadTarget(),
  onUploadTargetChange: vi.fn(),
  uploadGroupOptions: [] as { group_id: string; name: string }[],
  uploadGroupsLoading: false,
};

import type { IngestJobStatus } from "../../api/types";

export type UploadRow =
  | {
      filename: string;
      kind: "rejected";
      detail: string;
    }
  | {
      filename: string;
      kind: "unchanged";
      doc_id: string;
    }
  | {
      filename: string;
      kind: "job";
      doc_id: string;
      job_id: string;
      job: IngestJobStatus | null;
      streamError?: string | null;
      connectingHint?: string | null;
    };

import type { IngestStage } from "../../api/types";

const STAGE_LABEL: Record<IngestStage, string> = {
  parsing: "Docling (parsowanie)",
  chunking: "Chunkowanie",
  indexing: "Indeksowanie",
};

export function ingestStageLabel(stage: IngestStage): string {
  return STAGE_LABEL[stage];
}

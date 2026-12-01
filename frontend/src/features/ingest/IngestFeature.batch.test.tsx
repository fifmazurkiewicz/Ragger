import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IngestFeature } from "./IngestFeature";
import { ingestFeatureTestExtras } from "./ingestFeatureTestProps";

afterEach(() => cleanup());

describe("IngestFeature · batch_id (API-03)", () => {
  it("shows batch_id from upload response", () => {
    render(
      <IngestFeature
        uploadBusy={false}
        uploadError={null}
        uploadRows={[]}
        uploadBatchId="bat_01TEST"
        uploadIdempotencyReplayed={false}
        activeDocId={null}
        onUpload={vi.fn()}
        onSelectDocument={vi.fn()}
        onCancelJob={vi.fn()}
        cancelBusyJobId={null}
        {...ingestFeatureTestExtras}
      />,
    );
    expect(screen.getByText("bat_01TEST")).toBeTruthy();
  });

  it("shows Idempotency-Replayed hint when upload was replayed", () => {
    render(
      <IngestFeature
        uploadBusy={false}
        uploadError={null}
        uploadRows={[]}
        uploadBatchId="bat_02"
        uploadIdempotencyReplayed
        activeDocId={null}
        onUpload={vi.fn()}
        onSelectDocument={vi.fn()}
        onCancelJob={vi.fn()}
        cancelBusyJobId={null}
        {...ingestFeatureTestExtras}
      />,
    );
    expect(screen.getByText(/Idempotency-Replayed/)).toBeTruthy();
  });
});

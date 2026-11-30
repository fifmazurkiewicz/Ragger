import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IngestFeature } from "./IngestFeature";

afterEach(() => cleanup());

describe("IngestFeature · batch_id (API-03)", () => {
  it("shows batch_id from upload response", () => {
    render(
      <IngestFeature
        uploadBusy={false}
        uploadError={null}
        uploadRows={[]}
        uploadBatchId="bat_01TEST"
        activeDocId={null}
        onUpload={vi.fn()}
        onSelectDocument={vi.fn()}
        onCancelJob={vi.fn()}
        cancelBusyJobId={null}
      />,
    );
    expect(screen.getByText("bat_01TEST")).toBeTruthy();
  });
});

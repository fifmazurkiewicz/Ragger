import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IngestFeature } from "./IngestFeature";
import { ingestFeatureTestExtras } from "./ingestFeatureTestProps";
import {
  GROUP_REQUIRED_MESSAGE,
  groupUploadTarget,
  uploadBlockedReason,
} from "./uploadTarget";

afterEach(() => cleanup());

function renderWith(target: ReturnType<typeof groupUploadTarget>) {
  render(
    <IngestFeature
      uploadBusy={false}
      uploadError={null}
      uploadRows={[]}
      uploadBatchId={null}
      uploadIdempotencyReplayed={false}
      activeDocId={null}
      onUpload={vi.fn()}
      onSelectDocument={vi.fn()}
      onCancelJob={vi.fn()}
      cancelBusyJobId={null}
      {...ingestFeatureTestExtras}
      uploadTarget={target}
    />,
  );
}

describe("IngestFeature · document requires a group (D-142)", () => {
  it("blocks the dropzone and says why when no group is selected", () => {
    renderWith(groupUploadTarget(""));
    expect(screen.getByRole("alert").textContent).toBe(GROUP_REQUIRED_MESSAGE);
    const input = document.querySelector('input[type="file"]');
    expect(input).toBeTruthy();
    expect((input as HTMLInputElement).disabled).toBe(true);
  });

  it("allows upload once a group is selected", () => {
    renderWith(groupUploadTarget("pko"));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(
      (document.querySelector('input[type="file"]') as HTMLInputElement)
        .disabled,
    ).toBe(false);
  });

  it("treats a private catalog as a group", () => {
    expect(uploadBlockedReason({ kind: "private" })).toBeNull();
  });
});

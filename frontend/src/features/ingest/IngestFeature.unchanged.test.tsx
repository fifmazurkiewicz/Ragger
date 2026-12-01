import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IngestFeature } from "./IngestFeature";
import { ingestFeatureTestExtras } from "./ingestFeatureTestProps";

afterEach(() => cleanup());

function renderFeature(onSelectDocument = vi.fn()) {
  render(
    <IngestFeature
      uploadBusy={false}
      uploadError={null}
      uploadRows={[
        { filename: "a.pdf", kind: "unchanged", doc_id: "doc-1" },
        { filename: "bad.txt", kind: "rejected", detail: "invalid_pdf" },
      ]}
      uploadBatchId={null}
      uploadIdempotencyReplayed={false}
      activeDocId={null}
      onUpload={vi.fn()}
      onSelectDocument={onSelectDocument}
      onCancelJob={vi.fn()}
      cancelBusyJobId={null}
      {...ingestFeatureTestExtras}
    />,
  );
  return onSelectDocument;
}

describe("IngestFeature · unchanged upload (ING-09)", () => {
  it("says the file is already indexed instead of showing a job", () => {
    renderFeature();
    expect(screen.getByText(/ten plik jest już zaindeksowany/)).toBeTruthy();
    expect(screen.getByText("a.pdf")).toBeTruthy();
  });

  it("lets the user open the existing document", () => {
    const onSelect = renderFeature();
    fireEvent.click(screen.getByRole("button", { name: "Pokaż dokument" }));
    expect(onSelect).toHaveBeenCalledWith("doc-1");
  });

  it("does not report the whole batch as rejected when one file is unchanged", () => {
    renderFeature();
    expect(screen.queryByText(/Wszystkie pliki odrzucone/)).toBeNull();
  });
});

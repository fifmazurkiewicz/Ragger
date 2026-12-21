import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { PdfUploadDropzone } from "./PdfUploadDropzone";

beforeAll(() => {
  if (typeof globalThis.DataTransfer === "undefined") {
    class MockDataTransfer {
      private readonly _files: File[] = [];
      get files(): FileList {
        const list = this._files as File[] & {
          item(index: number): File | null;
        };
        list.item = (index) => this._files[index] ?? null;
        return list as FileList;
      }
      items = {
        add: (file: File) => {
          this._files.push(file);
        },
      };
    }
    globalThis.DataTransfer =
      MockDataTransfer as unknown as typeof DataTransfer;
  }
});

afterEach(() => cleanup());

describe("PdfUploadDropzone", () => {
  it("filters non-PDF on drop and calls onFiles", () => {
    const onFiles = vi.fn();
    const { container } = render(
      <PdfUploadDropzone disabled={false} onFiles={onFiles} />,
    );
    const zone = within(container).getByRole("button", {
      name: /przeciągnij tutaj pliki pdf/i,
    });

    const pdf = new File(["%PDF"], "report.pdf", { type: "application/pdf" });
    const txt = new File(["x"], "notes.txt", { type: "text/plain" });
    const dt = new DataTransfer();
    dt.items.add(pdf);
    dt.items.add(txt);

    fireEvent.drop(zone, { dataTransfer: dt });

    expect(onFiles).toHaveBeenCalledOnce();
    const list = onFiles.mock.calls[0][0] as FileList;
    expect(list.length).toBe(1);
    expect(list[0].name).toBe("report.pdf");
  });

  it("accepts a .docx file next to a PDF and skips other types", () => {
    const onFiles = vi.fn();
    const { container } = render(
      <PdfUploadDropzone disabled={false} onFiles={onFiles} />,
    );
    const zone = within(container).getByRole("button", {
      name: /przeciągnij tutaj pliki pdf/i,
    });
    const dt = new DataTransfer();
    dt.items.add(new File(["PK"], "regulamin.docx", { type: "" }));
    dt.items.add(new File(["x"], "makro.docm", { type: "" }));
    fireEvent.drop(zone, { dataTransfer: dt });
    const list = onFiles.mock.calls[0][0] as FileList;
    expect(Array.from(list).map((f) => f.name)).toEqual(["regulamin.docx"]);
  });

  it("ignores drop when disabled", () => {
    const onFiles = vi.fn();
    const { container } = render(
      <PdfUploadDropzone disabled onFiles={onFiles} />,
    );
    const zone = within(container).getByRole("button", {
      name: /przeciągnij tutaj pliki pdf/i,
    });
    const pdf = new File(["%PDF"], "a.pdf", { type: "application/pdf" });
    const dt = new DataTransfer();
    dt.items.add(pdf);
    fireEvent.drop(zone, { dataTransfer: dt });
    expect(onFiles).not.toHaveBeenCalled();
  });

  it("shows notice when only non-PDF files are dropped", () => {
    const onFiles = vi.fn();
    const { container } = render(
      <PdfUploadDropzone disabled={false} onFiles={onFiles} />,
    );
    const zone = within(container).getByRole("button", {
      name: /przeciągnij tutaj pliki pdf/i,
    });
    const dt = new DataTransfer();
    dt.items.add(new File(["x"], "notes.txt", { type: "text/plain" }));
    fireEvent.drop(zone, { dataTransfer: dt });
    expect(onFiles).not.toHaveBeenCalled();
    expect(
      screen.getByRole("status", { name: "Filtr uploadu PDF" }).textContent,
    ).toMatch(/nie jest PDF/i);
  });

  it("shows notice when some files are skipped", () => {
    const onFiles = vi.fn();
    const { container } = render(
      <PdfUploadDropzone disabled={false} onFiles={onFiles} />,
    );
    const zone = within(container).getByRole("button", {
      name: /przeciągnij tutaj pliki pdf/i,
    });
    const dt = new DataTransfer();
    dt.items.add(new File(["%PDF"], "a.pdf", { type: "application/pdf" }));
    dt.items.add(new File(["x"], "b.txt", { type: "text/plain" }));
    fireEvent.drop(zone, { dataTransfer: dt });
    expect(onFiles).toHaveBeenCalledOnce();
    expect(
      screen.getByRole("status", { name: "Filtr uploadu PDF" }).textContent,
    ).toMatch(/Pominięto 1 plik/i);
  });
});

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type DragEvent,
  type KeyboardEvent,
} from "react";

function isPdfFile(file: File): boolean {
  const name = file.name.toLowerCase();
  return (
    file.type === "application/pdf" ||
    name.endsWith(".pdf") ||
    (file.type === "" && name.endsWith(".pdf"))
  );
}

function filesToFileList(files: File[]): FileList {
  if (typeof DataTransfer !== "undefined") {
    const dt = new DataTransfer();
    for (const file of files) {
      dt.items.add(file);
    }
    return dt.files;
  }
  const shim = files as File[] & {
    item(index: number): File | null;
  };
  shim.item = (index: number) => files[index] ?? null;
  return shim;
}

export function PdfUploadDropzone({
  disabled,
  onFiles,
}: {
  disabled: boolean;
  onFiles: (fileList: FileList) => void;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);
  const dragDepthRef = useRef(0);

  const acceptFiles = useCallback(
    (fileList: FileList | null) => {
      if (!fileList?.length) return;
      const pdfs = Array.from(fileList).filter(isPdfFile);
      if (pdfs.length === 0) return;
      onFiles(filesToFileList(pdfs));
    },
    [onFiles],
  );

  useEffect(() => {
    if (!disabled && inputRef.current) {
      inputRef.current.value = "";
    }
  }, [disabled]);

  const onDragEnter = useCallback(
    (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      if (disabled) return;
      dragDepthRef.current += 1;
      setDragActive(true);
    },
    [disabled],
  );

  const onDragLeave = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragDepthRef.current -= 1;
    if (dragDepthRef.current <= 0) {
      dragDepthRef.current = 0;
      setDragActive(false);
    }
  }, []);

  const onDragOver = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const onDrop = useCallback(
    (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragDepthRef.current = 0;
      setDragActive(false);
      if (disabled) return;
      acceptFiles(e.dataTransfer.files);
    },
    [acceptFiles, disabled],
  );

  const openPicker = useCallback(() => {
    if (!disabled) inputRef.current?.click();
  }, [disabled]);

  const onKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (disabled) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openPicker();
      }
    },
    [disabled, openPicker],
  );

  return (
    <div
      className={`mt-4 rounded-xl border-2 border-dashed p-6 transition-colors motion-reduce:transition-none ${
        dragActive
          ? "border-slate-500 bg-slate-100"
          : "border-slate-300 bg-slate-50"
      } ${disabled ? "opacity-60" : ""}`}
      onDragEnter={onDragEnter}
      onDragLeave={onDragLeave}
      onDragOver={onDragOver}
      onDrop={onDrop}
    >
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept="application/pdf,.pdf"
        multiple
        className="peer sr-only"
        disabled={disabled}
        onChange={(e) => acceptFiles(e.target.files)}
      />
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-labelledby={`${inputId}-label`}
        className="flex min-h-11 cursor-pointer flex-col items-center gap-2 text-center outline-none peer-focus-visible:ring-2 peer-focus-visible:ring-slate-600 peer-focus-visible:ring-offset-2 focus-visible:ring-2 focus-visible:ring-slate-600 focus-visible:ring-offset-2"
        onClick={openPicker}
        onKeyDown={onKeyDown}
      >
        <p
          id={`${inputId}-label`}
          className="text-sm font-medium text-slate-800"
        >
          Przeciągnij tutaj pliki PDF
        </p>
        <p className="text-sm text-slate-600">
          lub{" "}
          <span className="font-medium text-slate-800 underline decoration-slate-400 underline-offset-2">
            wybierz z dysku
          </span>{" "}
          (wiele naraz)
        </p>
      </div>
    </div>
  );
}

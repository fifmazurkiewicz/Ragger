import type { CatalogListTarget } from "./catalogListTarget";

export function CatalogListTargetPicker({
  value,
  onChange,
  disabled,
}: {
  value: CatalogListTarget;
  onChange: (target: CatalogListTarget) => void;
  disabled?: boolean;
}) {
  const options: { id: CatalogListTarget; label: string }[] = [
    { id: "all", label: "Wszystkie" },
    { id: "my", label: "Mój katalog" },
    { id: "group", label: "Dokumenty grup" },
  ];

  return (
    <fieldset
      className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50/80 p-4"
      disabled={disabled}
    >
      <legend className="px-1 text-sm font-medium text-slate-900">
        Zakres listy
      </legend>
      <div
        className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:gap-3"
        role="radiogroup"
        aria-label="Zakres listy katalogu"
      >
        {options.map((opt) => (
          <label
            key={opt.id}
            className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-slate-800"
          >
            <input
              type="radio"
              name="catalog-list-target"
              className="size-4 shrink-0"
              checked={value === opt.id}
              onChange={() => onChange(opt.id)}
            />
            {opt.label}
          </label>
        ))}
      </div>
      <p className="text-sm text-slate-600">
        „Mój katalog” to dokumenty prywatne; „Dokumenty grup” — udostępnione w
        Twoich grupach (zgodnie z uprawnieniami).
      </p>
    </fieldset>
  );
}

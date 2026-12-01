import type { UploadGroupOption, UploadTarget } from "./uploadTarget";
import { groupUploadTarget, privateUploadTarget } from "./uploadTarget";

export function UploadTargetPicker({
  value,
  onChange,
  groups,
  groupsLoading,
  disabled,
}: {
  value: UploadTarget;
  onChange: (target: UploadTarget) => void;
  groups: UploadGroupOption[];
  groupsLoading: boolean;
  disabled?: boolean;
}) {
  const groupMode = value.kind === "group";
  const selectedGroupId =
    value.kind === "group" ? (value.group_ids[0] ?? "") : "";

  return (
    <fieldset
      className="mt-4 space-y-3 rounded-lg border border-slate-200 bg-slate-50/80 p-4"
      disabled={disabled}
    >
      <legend className="px-1 text-sm font-medium text-slate-900">
        Miejsce w katalogu
      </legend>
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:gap-4">
        <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-slate-800">
          <input
            type="radio"
            name="upload-target-kind"
            className="size-4 shrink-0"
            checked={!groupMode}
            onChange={() => onChange(privateUploadTarget())}
          />
          Mój katalog
        </label>
        {groups.length > 0 ? (
          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-slate-800">
            <input
              type="radio"
              name="upload-target-kind"
              className="size-4 shrink-0"
              checked={groupMode}
              onChange={() => {
                const gid = groups[0]?.group_id;
                if (gid) onChange(groupUploadTarget(gid));
              }}
            />
            Grupa
          </label>
        ) : null}
      </div>
      {groupsLoading ? (
        <p className="text-sm text-slate-600" role="status">
          Ładowanie grup…
        </p>
      ) : null}
      {!groupsLoading && groups.length === 0 ? (
        <p className="text-sm text-slate-600">
          Brak grup do uploadu — zaloguj się i poproś admina o członkostwo, albo
          wrzuć do własnego katalogu.
        </p>
      ) : null}
      {groupMode && groups.length > 0 ? (
        <label className="block text-sm text-slate-700">
          <span className="mb-1 block font-medium">Wybierz grupę</span>
          <select
            className="min-h-11 w-full max-w-md rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
            value={selectedGroupId}
            onChange={(e) => onChange(groupUploadTarget(e.target.value))}
            aria-label="Grupa docelowa uploadu"
          >
            {groups.map((g) => (
              <option key={g.group_id} value={g.group_id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </fieldset>
  );
}

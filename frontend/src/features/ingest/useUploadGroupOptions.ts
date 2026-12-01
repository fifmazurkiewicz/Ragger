import type { AuthSession } from "../auth/useAuthSession";
import type { UploadGroupOption } from "./uploadTarget";

export function useUploadGroupOptions(auth: AuthSession): {
  groups: UploadGroupOption[];
  loading: boolean;
} {
  const groups: UploadGroupOption[] = (auth.user?.groups ?? []).map((g) => ({
    group_id: g.group_id,
    name: g.name,
  }));
  return { groups, loading: auth.status === "checking" };
}

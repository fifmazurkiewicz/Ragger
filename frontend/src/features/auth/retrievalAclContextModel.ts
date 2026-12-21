import type { AuthUser } from "../../api/authClient";
import type { AuthSessionStatus } from "./useAuthSession";

export type RetrievalAclContextModel =
  | { kind: "checking" }
  | { kind: "unavailable" }
  | { kind: "anonymous" }
  | {
      kind: "session";
      login: string;
      role?: string;
      groupNames: string[];
      fullAccess: boolean;
    };

export function buildRetrievalAclContextModel(
  status: AuthSessionStatus,
  user: AuthUser | null,
): RetrievalAclContextModel {
  if (status === "checking") return { kind: "checking" };
  if (status === "unavailable") return { kind: "unavailable" };
  if (status !== "authenticated" || !user) return { kind: "anonymous" };
  const groupNames = (user.groups ?? []).map((g) => g.name);
  return {
    kind: "session",
    login: user.login,
    role: user.role,
    groupNames,
    fullAccess: user.access === "full",
  };
}

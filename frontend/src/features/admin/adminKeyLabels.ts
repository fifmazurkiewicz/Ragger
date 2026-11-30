import type { AdminScope } from "../../api/adminTypes";

export function formatAdminScopes(scopes: AdminScope[]): string {
  if (scopes.length === 0) return "—";
  return scopes.join(", ");
}

export function isAdminKeyActive(revokedAt: string | null): boolean {
  if (!revokedAt) return true;
  return new Date(revokedAt).getTime() > Date.now();
}

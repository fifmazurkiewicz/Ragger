export const RAGGER_SESSION_COOKIE = "ragger_session";

export function hasRaggerSessionCookie(
  cookieHeader: string | undefined,
): boolean {
  if (!cookieHeader?.trim()) return false;
  return cookieHeader.split(";").some((part) => {
    const trimmed = part.trim();
    const eq = trimmed.indexOf("=");
    const name = eq === -1 ? trimmed : trimmed.slice(0, eq);
    return name === RAGGER_SESSION_COOKIE;
  });
}

/** Dev Vite proxy: inject RAGGER_API_KEY Bearer only without session or explicit Authorization. */
export function shouldAttachDevApiKeyBearer(opts: {
  apiKey: string;
  authorizationHeader: string | string[] | undefined;
  cookieHeader: string | undefined;
}): boolean {
  if (!opts.apiKey) return false;
  if (opts.authorizationHeader) return false;
  if (hasRaggerSessionCookie(opts.cookieHeader)) return false;
  return true;
}

/**
 * Content-Security-Policy dla UI (RG-xss-csp). Treść PDF (chunki, odpowiedzi, review) jest
 * renderowana wyłącznie jako tekst; CSP to druga warstwa na wypadek błędu w komponencie.
 * W trybie dev Vite wstrzykuje inline preambułę React Refresh i używa WebSocketu HMR.
 */
export function buildCsp(dev: boolean): string {
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": dev ? ["'self'", "'unsafe-inline'"] : ["'self'"],
    // React `style={}` generuje inline style; skrypty pozostają zablokowane.
    "style-src": ["'self'", "'unsafe-inline'"],
    "img-src": ["'self'", "data:"],
    "connect-src": dev ? ["'self'", "ws:", "wss:"] : ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  return Object.entries(directives)
    .map(([name, values]) => `${name} ${values.join(" ")}`)
    .join("; ");
}

export function securityHeaders(dev: boolean): Record<string, string> {
  return {
    "Content-Security-Policy": buildCsp(dev),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
  };
}

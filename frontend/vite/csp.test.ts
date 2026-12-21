import { describe, expect, it } from "vitest";
import { buildCsp, securityHeaders } from "./csp";

describe("CSP (RG-xss-csp)", () => {
  it("produkcja: skrypty tylko z własnej domeny, bez inline i eval", () => {
    const csp = buildCsp(false);
    expect(csp).toContain("script-src 'self'");
    expect(csp).not.toMatch(/script-src[^;]*unsafe-(inline|eval)/);
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).not.toMatch(/connect-src[^;]*ws:/);
  });

  it("dev: inline tylko dla skryptów preambuły Vite, nigdy eval", () => {
    const csp = buildCsp(true);
    expect(csp).toMatch(/script-src[^;]*'unsafe-inline'/);
    expect(csp).not.toContain("unsafe-eval");
  });

  it("nagłówki zawierają nosniff i brak referrera", () => {
    expect(securityHeaders(false)).toMatchObject({
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
    });
  });
});

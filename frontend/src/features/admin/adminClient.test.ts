import { describe, expect, it, vi, afterEach } from "vitest";
import {
  adminLogin,
  adminLogout,
  describeAdminHttpError,
} from "../../api/adminClient";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("describeAdminHttpError", () => {
  it("explains missing admin routes", () => {
    expect(describeAdminHttpError(404)).toMatch(
      /nie jest jeszcze zamontowane/i,
    );
  });

  it("explains admin_not_configured", () => {
    expect(
      describeAdminHttpError(503, { error: "admin_not_configured" }),
    ).toMatch(/ADMIN_LOGIN/i);
  });
});

describe("adminLogin", () => {
  it("POSTs credentials with cookies", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo, init?: RequestInit) => {
        expect(init?.method).toBe("POST");
        expect(JSON.parse(String(init?.body))).toEqual({
          login: "admin",
          password: "pw",
        });
        return Promise.resolve(
          new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
        );
      }),
    );
    const res = await adminLogin("admin", "pw");
    expect(res.status).toBe("ok");
  });
});

describe("adminLogout", () => {
  it("POSTs logout", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((_input: RequestInfo, init?: RequestInit) => {
        expect(init?.method).toBe("POST");
        return Promise.resolve(
          new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
        );
      }),
    );
    await adminLogout();
  });
});

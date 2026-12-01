import { describe, expect, it, vi, afterEach } from "vitest";
import {
  addAdminGroupMember,
  adminLogin,
  adminLogout,
  createAdminUser,
  describeAdminHttpError,
  listAdminGroupMembers,
  listAdminUsers,
  removeAdminGroupMember,
  resetAdminUserPassword,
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

  it("explains user admin errors", () => {
    expect(describeAdminHttpError(404, { error: "unknown_user" })).toMatch(
      /nie ma takiego/i,
    );
    expect(describeAdminHttpError(409, { error: "login_taken" })).toMatch(
      /zajęty/i,
    );
    expect(describeAdminHttpError(403)).toMatch(/rol/i);
  });
});

describe("admin users client", () => {
  it("lists, creates and resets via /v1/admin/users", async () => {
    const calls: Array<[string, RequestInit | undefined]> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo, init?: RequestInit) => {
        calls.push([String(input), init]);
        const body = String(input).endsWith("/password")
          ? { status: "ok" }
          : init?.method === "POST"
            ? { id: "u1", login: "bob", role: "user" }
            : { items: [{ id: "u1", login: "bob", role: "user" }] };
        return Promise.resolve(
          new Response(JSON.stringify(body), { status: 200 }),
        );
      }),
    );
    expect(await listAdminUsers()).toEqual([
      { id: "u1", login: "bob", role: "user" },
    ]);
    await createAdminUser({ login: "bob", password: "pw", role: "user" });
    await resetAdminUserPassword("u 1", "new");
    expect(calls[0][0]).toBe("/v1/admin/users");
    expect(JSON.parse(String(calls[1][1]?.body))).toEqual({
      login: "bob",
      password: "pw",
      role: "user",
    });
    expect(calls[2][0]).toBe("/v1/admin/users/u%201/password");
    expect(JSON.parse(String(calls[2][1]?.body))).toEqual({
      new_password: "new",
    });
  });
});

describe("admin group members client", () => {
  it("lists, adds and removes via /v1/admin/groups/{id}/members", async () => {
    const calls: Array<[string, RequestInit | undefined]> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo, init?: RequestInit) => {
        calls.push([String(input), init]);
        if (init?.method === "PUT" || init?.method === "DELETE") {
          return Promise.resolve(new Response(null, { status: 204 }));
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [{ id: "u1", login: "bob", role: "user" }],
            }),
            { status: 200 },
          ),
        );
      }),
    );
    expect(await listAdminGroupMembers("g 1")).toEqual([
      { id: "u1", login: "bob", role: "user" },
    ]);
    await addAdminGroupMember("g 1", "u 1");
    await removeAdminGroupMember("g 1", "u 1");
    expect(calls[0][0]).toBe("/v1/admin/groups/g%201/members");
    expect(calls[1][0]).toBe("/v1/admin/groups/g%201/members/u%201");
    expect(calls[1][1]?.method).toBe("PUT");
    expect(calls[2][0]).toBe("/v1/admin/groups/g%201/members/u%201");
    expect(calls[2][1]?.method).toBe("DELETE");
  });

  it("raises a described error on failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ error: "unknown_group" }), {
            status: 404,
          }),
        ),
      ),
    );
    await expect(addAdminGroupMember("g", "u")).rejects.toMatchObject({
      status: 404,
      message: expect.stringMatching(/nie ma takiej grupy/i),
    });
  });

  it("explains unknown_group", () => {
    expect(describeAdminHttpError(404, { error: "unknown_group" })).toMatch(
      /nie ma takiej grupy/i,
    );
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

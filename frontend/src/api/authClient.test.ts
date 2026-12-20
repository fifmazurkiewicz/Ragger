import { afterEach, expect, it, vi } from "vitest";
import {
  authChangePassword,
  authLogin,
  authLogout,
  describeAuthHttpError,
  fetchMe,
} from "./authClient";
import { HttpError } from "./http";

afterEach(() => {
  vi.unstubAllGlobals();
});

function stubFetch(response: Response) {
  const fn = vi.fn(() => Promise.resolve(response));
  vi.stubGlobal("fetch", fn);
  return fn;
}

it("login posts credentials with cookies and accepts nested user", async () => {
  const fn = stubFetch(
    new Response(JSON.stringify({ user: { login: "ala", role: "user" } })),
  );
  const user = await authLogin("ala", "pw");
  expect(user).toEqual({
    login: "ala",
    role: "user",
    user_id: undefined,
    display_name: undefined,
  });
  const [url, init] = fn.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe("/v1/auth/login");
  expect(init.method).toBe("POST");
  expect(init.credentials).toBe("include");
  expect(JSON.parse(String(init.body))).toEqual({
    login: "ala",
    password: "pw",
  });
});

it("login maps 401 to a Polish message", async () => {
  stubFetch(
    new Response(JSON.stringify({ error: "invalid" }), { status: 401 }),
  );
  await expect(authLogin("a", "b")).rejects.toMatchObject({
    status: 401,
    message: "Nieprawidłowy login lub hasło.",
  });
});

it("me returns flat user, null on 401 and rethrows other errors", async () => {
  stubFetch(new Response(JSON.stringify({ username: "bob" })));
  expect((await fetchMe())?.login).toBe("bob");

  stubFetch(new Response("", { status: 401 }));
  expect(await fetchMe()).toBeNull();

  stubFetch(new Response("", { status: 404 }));
  await expect(fetchMe()).rejects.toBeInstanceOf(HttpError);
});

it("me preserves full-access admin status", async () => {
  stubFetch(
    new Response(
      JSON.stringify({
        id: "admin",
        login: "Administrator",
        role: "admin",
        groups: [],
        access: "full",
      }),
    ),
  );

  await expect(fetchMe()).resolves.toMatchObject({
    login: "Administrator",
    role: "admin",
    access: "full",
  });
});

it("logout and change-password use POST with cookies", async () => {
  const fn = stubFetch(new Response(null, { status: 204 }));
  await authLogout();
  await authChangePassword("old", "new");
  const calls = fn.mock.calls as unknown as Array<[string, RequestInit]>;
  expect(calls[0]![0]).toBe("/v1/auth/logout");
  expect(calls[0]![1].credentials).toBe("include");
  expect(calls[1]![0]).toBe("/v1/auth/change-password");
  expect(JSON.parse(String(calls[1]![1].body))).toEqual({
    current_password: "old",
    new_password: "new",
  });
});

it("describes missing backend and detail errors", () => {
  expect(describeAuthHttpError(404, "me")).toMatch(/AUTH-02/);
  expect(
    describeAuthHttpError(403, "change_password", {
      error: "invalid_current_password",
    }),
  ).toBe("Aktualne hasło jest nieprawidłowe.");
  expect(
    describeAuthHttpError(422, "change_password", {
      error: "x",
      detail: "za krótkie",
    }),
  ).toBe("za krótkie");
});

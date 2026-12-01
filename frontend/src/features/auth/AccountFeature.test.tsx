import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { AccountFeature } from "./AccountFeature";
import { ChangePasswordPanel } from "./ChangePasswordPanel";
import { UserBar } from "./UserBar";
import { useAuthSession } from "./useAuthSession";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function Harness() {
  const auth = useAuthSession();
  return (
    <>
      <UserBar auth={auth} onOpenAccount={() => {}} />
      <AccountFeature auth={auth} />
    </>
  );
}

it("login flow shows user in bar and profile, logout returns to form", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      if (input === "/v1/auth/me") return Promise.resolve(json({}, 401));
      if (input === "/v1/auth/login") {
        const body = JSON.parse(String(init?.body)) as { password: string };
        return Promise.resolve(
          body.password === "ok"
            ? json({ user: { login: "ala", role: "admin" } })
            : json({ error: "invalid_credentials" }, 401),
        );
      }
      if (input === "/v1/auth/logout") {
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      return Promise.reject(new Error(`unexpected ${input}`));
    }),
  );
  render(<Harness />);
  await screen.findByText("Niezalogowany");

  fireEvent.change(screen.getByLabelText("Login"), {
    target: { value: "ala" },
  });
  fireEvent.change(screen.getByLabelText("Hasło"), {
    target: { value: "zle" },
  });
  fireEvent.click(screen.getAllByRole("button", { name: "Zaloguj" }).at(-1)!);
  expect((await screen.findByRole("alert")).textContent).toMatch(
    /Nieprawidłowy login/,
  );

  fireEvent.change(screen.getByLabelText("Hasło"), { target: { value: "ok" } });
  fireEvent.click(screen.getAllByRole("button", { name: "Zaloguj" }).at(-1)!);
  expect(await screen.findByText(/Zalogowano jako/)).toBeTruthy();
  expect(screen.getByText("Profil")).toBeTruthy();
  expect(screen.getByText("Zmiana hasła")).toBeTruthy();

  fireEvent.click(screen.getAllByRole("button", { name: "Wyloguj" })[0]!);
  expect(await screen.findByText("Niezalogowany")).toBeTruthy();
  expect(screen.getByLabelText("Login")).toBeTruthy();
});

it("shows unavailable when auth endpoints are missing (404)", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(json({ error: "not_found" }, 404))),
  );
  render(<Harness />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/AUTH-02/);
  expect(screen.getByText("Konta niedostępne")).toBeTruthy();
});

it("ChangePasswordPanel validates match, submits and reports errors", async () => {
  const onChange = vi
    .fn<(c: string, n: string) => Promise<void>>()
    .mockRejectedValueOnce(new Error("Aktualne hasło jest nieprawidłowe."))
    .mockResolvedValueOnce(undefined);
  render(<ChangePasswordPanel onChangePassword={onChange} />);

  const btn = screen.getByRole("button", { name: "Zmień hasło" });
  fireEvent.change(screen.getByLabelText("Aktualne hasło"), {
    target: { value: "old" },
  });
  fireEvent.change(screen.getByLabelText("Nowe hasło"), {
    target: { value: "new-pass" },
  });
  fireEvent.change(screen.getByLabelText("Powtórz nowe hasło"), {
    target: { value: "other" },
  });
  expect(screen.getByText(/nie są identyczne/)).toBeTruthy();
  expect((btn as HTMLButtonElement).disabled).toBe(true);

  fireEvent.change(screen.getByLabelText("Powtórz nowe hasło"), {
    target: { value: "new-pass" },
  });
  fireEvent.click(btn);
  expect((await screen.findByRole("alert")).textContent).toMatch(
    /nieprawidłowe/,
  );
  expect(onChange).toHaveBeenCalledWith("old", "new-pass");

  fireEvent.click(btn);
  await waitFor(() =>
    expect(screen.getByText("Hasło zostało zmienione.")).toBeTruthy(),
  );
  expect((screen.getByLabelText("Nowe hasło") as HTMLInputElement).value).toBe(
    "",
  );
});

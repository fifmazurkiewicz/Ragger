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
import { adminLogin, adminLogout } from "../../api/adminClient";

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

it("shows full access for the dev administrator session", async () => {
  let adminSession = false;
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string) => {
      if (input === "/v1/admin/login") {
        adminSession = true;
        return Promise.resolve(json({ status: "ok" }));
      }
      if (input === "/v1/admin/logout") {
        adminSession = false;
        return Promise.resolve(json({ status: "ok" }));
      }
      if (input === "/v1/auth/me") {
        return Promise.resolve(
          adminSession
            ? json({
                id: "admin",
                login: "Administrator",
                role: "admin",
                groups: [],
                access: "full",
              })
            : json({}, 401),
        );
      }
      return Promise.reject(new Error(`unexpected ${input}`));
    }),
  );

  render(<Harness />);

  await screen.findByText("Niezalogowany");
  await adminLogin("admin", "password");

  expect(
    (await screen.findAllByText("Administrator · pełny dostęp")).length,
  ).toBeGreaterThanOrEqual(1);
  expect(screen.queryByText("Niezalogowany")).toBeNull();

  await adminLogout();
  await screen.findByText("Niezalogowany");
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
    target: { value: "new-password-12" },
  });
  fireEvent.change(screen.getByLabelText("Powtórz nowe hasło"), {
    target: { value: "other" },
  });
  expect(screen.getByText(/nie są identyczne/)).toBeTruthy();
  expect((btn as HTMLButtonElement).disabled).toBe(true);

  fireEvent.change(screen.getByLabelText("Powtórz nowe hasło"), {
    target: { value: "new-password-12" },
  });
  fireEvent.click(btn);
  expect((await screen.findByRole("alert")).textContent).toMatch(
    /nieprawidłowe/,
  );
  expect(onChange).toHaveBeenCalledWith("old", "new-password-12");

  fireEvent.click(btn);
  await waitFor(() =>
    expect(screen.getByText("Hasło zostało zmienione.")).toBeTruthy(),
  );
  expect((screen.getByLabelText("Nowe hasło") as HTMLInputElement).value).toBe(
    "",
  );
});

function fillChangePassword(next: string, confirm = next) {
  fireEvent.change(screen.getByLabelText("Aktualne hasło"), {
    target: { value: "old" },
  });
  fireEvent.change(screen.getByLabelText("Nowe hasło"), {
    target: { value: next },
  });
  fireEvent.change(screen.getByLabelText("Powtórz nowe hasło"), {
    target: { value: confirm },
  });
}

it("ChangePasswordPanel blocks passwords shorter than 12 characters without a request", () => {
  const onChange = vi.fn<(c: string, n: string) => Promise<void>>();
  render(<ChangePasswordPanel onChangePassword={onChange} />);
  const btn = screen.getByRole("button", { name: "Zmień hasło" });

  fillChangePassword("a".repeat(11));
  expect(screen.getByText(/co najmniej 12 znaków/)).toBeTruthy();
  expect((btn as HTMLButtonElement).disabled).toBe(true);
  fireEvent.submit(btn.closest("form")!);
  expect(onChange).not.toHaveBeenCalled();

  fillChangePassword("a".repeat(12));
  expect(screen.queryByText(/co najmniej 12 znaków/)).toBeNull();
  expect((btn as HTMLButtonElement).disabled).toBe(false);
});

it("ChangePasswordPanel blocks passwords longer than 256 characters", () => {
  const onChange = vi.fn<(c: string, n: string) => Promise<void>>();
  render(<ChangePasswordPanel onChangePassword={onChange} />);
  const btn = screen.getByRole("button", { name: "Zmień hasło" });

  fillChangePassword("a".repeat(257));
  expect(screen.getByText(/najwyżej 256 znaków/)).toBeTruthy();
  expect((btn as HTMLButtonElement).disabled).toBe(true);

  fillChangePassword("a".repeat(256));
  expect(screen.queryByText(/najwyżej 256 znaków/)).toBeNull();
  expect((btn as HTMLButtonElement).disabled).toBe(false);
});

it("ChangePasswordPanel counts characters like the backend (code points, not UTF-16 units)", () => {
  const onChange = vi.fn<(c: string, n: string) => Promise<void>>();
  render(<ChangePasswordPanel onChangePassword={onChange} />);
  const btn = screen.getByRole("button", { name: "Zmień hasło" });

  // 6 emoji = 12 UTF-16 units, ale tylko 6 znaków.
  fillChangePassword("😀".repeat(6));
  expect(screen.getByText(/co najmniej 12 znaków/)).toBeTruthy();
  expect((btn as HTMLButtonElement).disabled).toBe(true);

  fillChangePassword("😀".repeat(12));
  expect((btn as HTMLButtonElement).disabled).toBe(false);
});

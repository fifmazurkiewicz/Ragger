import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminUser } from "../../api/adminTypes";
import { HttpError } from "../../api/http";
import { AdminUsersPanel } from "./AdminUsersPanel";

const mocks = vi.hoisted(() => ({
  listAdminUsers: vi.fn(),
  createAdminUser: vi.fn(),
  resetAdminUserPassword: vi.fn(),
}));

vi.mock("../../api/adminClient", () => ({
  describeAdminHttpError: (status: number) => `HTTP ${status}`,
  ...mocks,
}));

const alice: AdminUser = { id: "u-1", login: "alice", role: "user" };
const root: AdminUser = { id: "u-2", login: "root", role: "admin" };
const PASSWORD = "an entirely new passphrase";

beforeEach(() => {
  mocks.listAdminUsers.mockReset().mockResolvedValue([alice, root]);
  mocks.createAdminUser.mockReset().mockResolvedValue(undefined);
  mocks.resetAdminUserPassword.mockReset().mockResolvedValue(undefined);
});

afterEach(() => cleanup());

describe("AdminUsersPanel", () => {
  it("renders nothing and does not fetch when disabled", () => {
    const { container } = render(<AdminUsersPanel enabled={false} />);
    expect(container.firstChild).toBeNull();
    expect(mocks.listAdminUsers).not.toHaveBeenCalled();
  });

  it("lists users with roles", async () => {
    render(<AdminUsersPanel enabled />);
    expect(await screen.findByText("alice")).toBeTruthy();
    expect(screen.getByText("root")).toBeTruthy();
    const rootRow = screen.getByText("root").closest("li") as HTMLElement;
    expect(within(rootRow).getByText("administrator")).toBeTruthy();
    const aliceRow = screen.getByText("alice").closest("li") as HTMLElement;
    expect(within(aliceRow).getByText("użytkownik")).toBeTruthy();
  });

  it("creates a user and refreshes the list", async () => {
    render(<AdminUsersPanel enabled />);
    await screen.findByText("alice");
    const submit = screen.getByRole("button", { name: /utwórz użytkownika/i });
    expect((submit as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Login"), {
      target: { value: " bob " },
    });
    fireEvent.change(screen.getByLabelText(/hasło początkowe/i), {
      target: { value: "short" },
    });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/hasło początkowe/i), {
      target: { value: PASSWORD },
    });
    fireEvent.change(screen.getByLabelText("Rola"), {
      target: { value: "admin" },
    });
    fireEvent.click(submit);

    await waitFor(() => {
      expect(mocks.createAdminUser).toHaveBeenCalledWith({
        login: "bob",
        password: PASSWORD,
        role: "admin",
      });
    });
    expect(
      await screen.findByText(/utworzono użytkownika „bob”/i),
    ).toBeTruthy();
    expect(mocks.listAdminUsers).toHaveBeenCalledTimes(2);
    expect((screen.getByLabelText("Login") as HTMLInputElement).value).toBe("");
  });

  it("shows API error when creating fails", async () => {
    mocks.createAdminUser.mockRejectedValue(
      new HttpError("x", 409, { error: "login_taken" }),
    );
    render(<AdminUsersPanel enabled />);
    await screen.findByText("alice");
    fireEvent.change(screen.getByLabelText("Login"), {
      target: { value: "alice" },
    });
    fireEvent.change(screen.getByLabelText(/hasło początkowe/i), {
      target: { value: PASSWORD },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /utwórz użytkownika/i }),
    );
    expect((await screen.findByRole("alert")).textContent).toBe("HTTP 409");
  });

  it("resets a password only when both fields match and are long enough", async () => {
    render(<AdminUsersPanel enabled />);
    await screen.findByText("alice");
    fireEvent.click(
      screen.getByRole("button", { name: "Resetuj hasło: alice" }),
    );

    const submit = screen.getByRole("button", { name: /ustaw hasło/i });
    const fields = screen.getAllByLabelText(/nowe hasło/i);
    fireEvent.change(fields[0], { target: { value: PASSWORD } });
    fireEvent.change(screen.getByLabelText(/powtórz nowe hasło/i), {
      target: { value: "different passphrase" },
    });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/hasła nie są identyczne/i)).toBeTruthy();

    fireEvent.change(screen.getByLabelText(/powtórz nowe hasło/i), {
      target: { value: PASSWORD },
    });
    fireEvent.click(submit);

    await waitFor(() => {
      expect(mocks.resetAdminUserPassword).toHaveBeenCalledWith(
        "u-1",
        PASSWORD,
      );
    });
    expect(
      await screen.findByText(/hasło użytkownika „alice” zresetowane/i),
    ).toBeTruthy();
    expect(screen.queryByRole("form", { name: /reset hasła/i })).toBeNull();
  });

  it("shows list error (e.g. 403)", async () => {
    mocks.listAdminUsers.mockRejectedValue(new HttpError("x", 403));
    render(<AdminUsersPanel enabled />);
    expect((await screen.findByRole("alert")).textContent).toBe("HTTP 403");
  });
});

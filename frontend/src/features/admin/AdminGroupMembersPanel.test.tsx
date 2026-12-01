import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AdminGroup, AdminUser } from "../../api/adminTypes";
import { HttpError } from "../../api/http";
import { AdminGroupMembersPanel } from "./AdminGroupMembersPanel";

const mocks = vi.hoisted(() => ({
  listAdminUsers: vi.fn(),
  listAdminGroupMembers: vi.fn(),
  addAdminGroupMember: vi.fn(),
  removeAdminGroupMember: vi.fn(),
}));

vi.mock("../../api/adminClient", () => ({
  describeAdminHttpError: (status: number) => `HTTP ${status}`,
  ...mocks,
}));

const alice: AdminUser = { id: "u-1", login: "alice", role: "user" };
const root: AdminUser = { id: "u-2", login: "root", role: "admin" };
const groups: AdminGroup[] = [
  { group_id: "g-1", name: "Zespół A", created_at: "2026-12-01T00:00:00Z" },
];

beforeEach(() => {
  mocks.listAdminUsers.mockReset().mockResolvedValue([alice, root]);
  mocks.listAdminGroupMembers.mockReset().mockResolvedValue([alice]);
  mocks.addAdminGroupMember.mockReset().mockResolvedValue(undefined);
  mocks.removeAdminGroupMember.mockReset().mockResolvedValue(undefined);
});

afterEach(() => cleanup());

async function openGroup() {
  render(<AdminGroupMembersPanel enabled groups={groups} />);
  await waitFor(() => expect(mocks.listAdminUsers).toHaveBeenCalled());
  fireEvent.change(screen.getByLabelText("Grupa"), {
    target: { value: "g-1" },
  });
  await screen.findByRole("list", { name: /członkowie: zespół a/i });
}

describe("AdminGroupMembersPanel", () => {
  it("renders nothing and does not fetch when disabled", () => {
    const { container } = render(
      <AdminGroupMembersPanel enabled={false} groups={groups} />,
    );
    expect(container.firstChild).toBeNull();
    expect(mocks.listAdminUsers).not.toHaveBeenCalled();
  });

  it("loads members of the selected group", async () => {
    await openGroup();
    expect(mocks.listAdminGroupMembers).toHaveBeenCalledWith("g-1");
    expect(screen.getByText("alice")).toBeTruthy();
  });

  it("offers only non-members and adds the chosen user", async () => {
    await openGroup();
    const select = screen.getByLabelText("Użytkownik") as HTMLSelectElement;
    expect([...select.options].map((o) => o.text)).toEqual([
      "— wybierz użytkownika —",
      "root",
    ]);
    const submit = screen.getByRole("button", { name: /dodaj do grupy/i });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    mocks.listAdminGroupMembers.mockResolvedValue([alice, root]);
    fireEvent.change(select, { target: { value: "u-2" } });
    fireEvent.click(submit);
    await waitFor(() =>
      expect(mocks.addAdminGroupMember).toHaveBeenCalledWith("g-1", "u-2"),
    );
    expect(await screen.findByText(/dodano „root” do grupy/i)).toBeTruthy();
    expect(mocks.listAdminGroupMembers).toHaveBeenCalledTimes(2);
  });

  it("removes a member", async () => {
    await openGroup();
    mocks.listAdminGroupMembers.mockResolvedValue([]);
    fireEvent.click(
      screen.getByRole("button", { name: "Usuń z grupy: alice" }),
    );
    await waitFor(() =>
      expect(mocks.removeAdminGroupMember).toHaveBeenCalledWith("g-1", "u-1"),
    );
    expect(await screen.findByText(/usunięto „alice” z grupy/i)).toBeTruthy();
    expect(await screen.findByText(/brak członków/i)).toBeTruthy();
  });

  it("shows the API error when assigning fails", async () => {
    await openGroup();
    mocks.addAdminGroupMember.mockRejectedValue(
      new HttpError("x", 404, { error: "unknown_user" }),
    );
    fireEvent.change(screen.getByLabelText("Użytkownik"), {
      target: { value: "u-2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /dodaj do grupy/i }));
    expect((await screen.findByRole("alert")).textContent).toBe("HTTP 404");
  });
});

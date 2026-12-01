import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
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
const bob: AdminUser = { id: "u-2", login: "bob", role: "user" };
const root: AdminUser = { id: "u-3", login: "root", role: "admin" };
const pko: AdminGroup = {
  group_id: "g-pko",
  name: "pko-bp",
  created_at: "2026-12-01T00:00:00Z",
};
const hr: AdminGroup = {
  group_id: "g-hr",
  name: "hr",
  created_at: "2026-12-01T00:00:00Z",
};

beforeEach(() => {
  mocks.listAdminUsers.mockReset().mockResolvedValue([alice, bob, root]);
  mocks.listAdminGroupMembers
    .mockReset()
    .mockImplementation((groupId: string) =>
      Promise.resolve(groupId === "g-pko" ? [alice] : []),
    );
  mocks.addAdminGroupMember.mockReset().mockResolvedValue(undefined);
  mocks.removeAdminGroupMember.mockReset().mockResolvedValue(undefined);
});

afterEach(() => cleanup());

describe("AdminGroupMembersPanel", () => {
  it("renders nothing and does not fetch when disabled", () => {
    const { container } = render(
      <AdminGroupMembersPanel enabled={false} groups={[pko]} />,
    );
    expect(container.firstChild).toBeNull();
    expect(mocks.listAdminUsers).not.toHaveBeenCalled();
    expect(mocks.listAdminGroupMembers).not.toHaveBeenCalled();
  });

  it("explains that a group must exist first", () => {
    render(<AdminGroupMembersPanel enabled groups={[]} />);
    expect(screen.getByText(/najpierw utwórz grupę/i)).toBeTruthy();
    expect(mocks.listAdminGroupMembers).not.toHaveBeenCalled();
  });

  it("lists members of the first group and offers only non-members to add", async () => {
    render(<AdminGroupMembersPanel enabled groups={[pko, hr]} />);
    const members = await screen.findByRole("list", {
      name: /członkowie grupy/i,
    });
    expect(within(members).getByText("alice")).toBeTruthy();
    expect(mocks.listAdminGroupMembers).toHaveBeenCalledWith(
      "g-pko",
      expect.anything(),
    );

    const picker = screen.getByLabelText(/użytkownik do dodania/i);
    const options = within(picker)
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(options).toContain("bob");
    expect(options).toContain("root");
    expect(options).not.toContain("alice");
  });

  it("switches group and reloads members", async () => {
    render(<AdminGroupMembersPanel enabled groups={[pko, hr]} />);
    await screen.findByText("alice");
    fireEvent.change(screen.getByLabelText("Grupa"), {
      target: { value: "g-hr" },
    });
    await waitFor(() => {
      expect(mocks.listAdminGroupMembers).toHaveBeenCalledWith(
        "g-hr",
        expect.anything(),
      );
    });
    expect(await screen.findByText(/brak członków/i)).toBeTruthy();
  });

  it("adds a user to the group and refreshes members", async () => {
    render(<AdminGroupMembersPanel enabled groups={[pko]} />);
    await screen.findByText("alice");
    const add = screen.getByRole("button", { name: /dodaj do grupy/i });
    fireEvent.change(screen.getByLabelText(/użytkownik do dodania/i), {
      target: { value: "u-2" },
    });
    mocks.listAdminGroupMembers.mockResolvedValue([alice, bob]);
    fireEvent.click(add);

    await waitFor(() => {
      expect(mocks.addAdminGroupMember).toHaveBeenCalledWith("g-pko", "u-2");
    });
    expect(
      await screen.findByText(/dodano „bob” do grupy „pko-bp”/i),
    ).toBeTruthy();
    const members = screen.getByRole("list", { name: /członkowie grupy/i });
    expect(await within(members).findByText("bob")).toBeTruthy();
  });

  it("disables add when there is nobody left to add", async () => {
    mocks.listAdminUsers.mockResolvedValue([alice]);
    render(<AdminGroupMembersPanel enabled groups={[pko]} />);
    await screen.findByText("alice");
    expect(
      (
        screen.getByRole("button", {
          name: /dodaj do grupy/i,
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
  });

  it("removes a member and refreshes the list", async () => {
    render(<AdminGroupMembersPanel enabled groups={[pko]} />);
    await screen.findByText("alice");
    mocks.listAdminGroupMembers.mockResolvedValue([]);
    fireEvent.click(
      screen.getByRole("button", { name: /usuń z grupy: alice/i }),
    );

    await waitFor(() => {
      expect(mocks.removeAdminGroupMember).toHaveBeenCalledWith("g-pko", "u-1");
    });
    expect(
      await screen.findByText(/usunięto „alice” z grupy „pko-bp”/i),
    ).toBeTruthy();
    expect(await screen.findByText(/brak członków/i)).toBeTruthy();
  });

  it("shows the API error when adding fails", async () => {
    mocks.addAdminGroupMember.mockRejectedValue(
      new HttpError("x", 404, { error: "unknown_user" }),
    );
    render(<AdminGroupMembersPanel enabled groups={[pko]} />);
    await screen.findByText("alice");
    fireEvent.change(screen.getByLabelText(/użytkownik do dodania/i), {
      target: { value: "u-2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /dodaj do grupy/i }));
    expect((await screen.findByRole("alert")).textContent).toBe("HTTP 404");
  });

  it("shows the API error when members cannot be loaded", async () => {
    mocks.listAdminGroupMembers.mockRejectedValue(
      new HttpError("x", 404, { error: "unknown_group" }),
    );
    render(<AdminGroupMembersPanel enabled groups={[pko]} />);
    expect((await screen.findByRole("alert")).textContent).toBe("HTTP 404");
  });
});

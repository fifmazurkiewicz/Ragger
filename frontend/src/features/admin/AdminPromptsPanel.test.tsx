import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AdminPrompt } from "../../api/adminTypes";
import { AdminPromptsPanel } from "./AdminPromptsPanel";

const sample: AdminPrompt[] = [
  {
    name: "answer",
    body: "default answer",
    default_body: "default answer",
    overridden: false,
    updated_at: null,
  },
];

vi.mock("../../api/adminClient", () => ({
  describeAdminHttpError: (status: number) => `HTTP ${status}`,
  listAdminPrompts: vi.fn(async () => sample),
  putAdminPrompt: vi.fn(async (_name: string, body: string) => ({
    name: "answer",
    body,
    default_body: "default answer",
    overridden: true,
    updated_at: "2026-11-30T12:00:00Z",
  })),
  resetAdminPrompt: vi.fn(async () => undefined),
}));

afterEach(() => cleanup());

describe("AdminPromptsPanel", () => {
  it("loads prompts and saves override", async () => {
    const { putAdminPrompt } = await import("../../api/adminClient");
    render(<AdminPromptsPanel enabled />);
    await screen.findByRole("button", { name: /answer/i });
    const editor = screen.getByLabelText(/treść answer/i);
    fireEvent.change(editor, { target: { value: "nowy prompt" } });
    fireEvent.click(screen.getByRole("button", { name: /^zapisz$/i }));
    await waitFor(() => {
      expect(putAdminPrompt).toHaveBeenCalledWith("answer", "nowy prompt");
    });
    expect(await screen.findByText(/zapisano nadpisanie/i)).toBeTruthy();
  });
});

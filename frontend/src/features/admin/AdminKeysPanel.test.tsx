import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AdminKeyInfo } from "../../api/adminTypes";
import { AdminKeysPanel } from "./AdminKeysPanel";

const sample: AdminKeyInfo[] = [
  {
    key_id: "key-1",
    app_name: "simplybot",
    group_ids: ["g1"],
    scopes: ["read"],
    rate_limit_per_minute: 60,
    created_at: "2026-11-30T12:00:00Z",
    revoked_at: null,
  },
];

afterEach(() => cleanup());

describe("AdminKeysPanel", () => {
  it("calls onRevoke", () => {
    const onRevoke = vi.fn();
    render(
      <AdminKeysPanel
        keys={sample}
        groups={[{ group_id: "g1", name: "simplybot", created_at: "" }]}
        revokeBusyKeyId={null}
        onRevoke={onRevoke}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /unieważnij/i }));
    expect(onRevoke).toHaveBeenCalledWith("key-1", "simplybot");
  });
});

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { UploadTargetPicker } from "./UploadTargetPicker";
import { groupUploadTarget, privateUploadTarget } from "./uploadTarget";

afterEach(() => cleanup());

describe("UploadTargetPicker", () => {
  it("switches to group target with selected group", () => {
    const onChange = vi.fn();
    render(
      <UploadTargetPicker
        value={privateUploadTarget()}
        onChange={onChange}
        groups={[
          { group_id: "g1", name: "Alpha" },
          { group_id: "g2", name: "Beta" },
        ]}
        groupsLoading={false}
      />,
    );
    fireEvent.click(screen.getByRole("radio", { name: /grupa/i }));
    expect(onChange).toHaveBeenCalledWith(groupUploadTarget("g1"));
  });
});

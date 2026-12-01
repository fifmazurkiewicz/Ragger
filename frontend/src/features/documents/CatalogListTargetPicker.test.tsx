import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CatalogListTargetPicker } from "./CatalogListTargetPicker";

afterEach(() => cleanup());

describe("CatalogListTargetPicker", () => {
  it("changes catalog list target", () => {
    const onChange = vi.fn();
    render(<CatalogListTargetPicker value="all" onChange={onChange} />);
    fireEvent.click(screen.getByRole("radio", { name: /mój katalog/i }));
    expect(onChange).toHaveBeenCalledWith("my");
  });
});

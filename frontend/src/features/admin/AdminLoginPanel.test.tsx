import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AdminLoginPanel } from "./AdminLoginPanel";

describe("AdminLoginPanel", () => {
  it("submits login and password", () => {
    const onSubmit = vi.fn();
    render(<AdminLoginPanel busy={false} error={null} onSubmit={onSubmit} />);
    fireEvent.change(screen.getByLabelText(/login/i), {
      target: { value: "admin" },
    });
    fireEvent.change(screen.getByLabelText(/hasło/i), {
      target: { value: "secret" },
    });
    fireEvent.click(screen.getByRole("button", { name: /zaloguj/i }));
    expect(onSubmit).toHaveBeenCalledWith("admin", "secret");
  });
});

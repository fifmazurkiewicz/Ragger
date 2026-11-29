import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AppShell } from "./AppShell";

it("navigation sets aria-current and announces local mode", () => {
  const onNavigate = vi.fn();
  render(
    <AppShell
      activeNav="search"
      onNavigate={onNavigate}
      backendHealth="ok"
      qdrantHealth="ok"
      searchMockBanner={false}
      envMockEnabled={false}
      mockDataBanner={false}
    >
      <p>Treść</p>
    </AppShell>,
  );
  expect(screen.getByText(/tryb lokalny/i)).toBeTruthy();
  expect(screen.getByText(/Sprawdzanie|Backend:/)).toBeTruthy();
  const docs = screen.getByRole("button", { name: "Sekcja Dokumenty" });
  fireEvent.click(docs);
  expect(onNavigate).toHaveBeenCalledWith("documents");
  expect(
    screen
      .getByRole("button", { name: "Sekcja Search" })
      .getAttribute("aria-current"),
  ).toBe("page");
  expect(
    screen.getByRole("button", { name: "Sekcja Answer" }),
  ).toBeTruthy();
});

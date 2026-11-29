import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows pending while health is loading", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
  render(<App />);
  expect(screen.getByRole("status").textContent).toContain("Sprawdzanie");
});

it("reports a healthy backend", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok" }))),
  );
  render(<App />);
  expect(await screen.findByText("Backend działa")).toBeTruthy();
});

it.each([
  () => Promise.reject(new Error("offline")),
  () => Promise.resolve(new Response("error", { status: 503 })),
  () => Promise.resolve(new Response(JSON.stringify({ status: "bad" }))),
  () => Promise.resolve(new Response("not json")),
])(
  "shows unavailable when health cannot be confirmed (%#)",
  async (response) => {
    vi.stubGlobal("fetch", vi.fn(response));
    render(<App />);
    expect(await screen.findByText("Backend niedostępny")).toBeTruthy();
  },
);

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { fetchJson } from "../../api/http";
import { useAuthSession } from "./useAuthSession";

function SessionProbe() {
  const auth = useAuthSession();
  return (
    <p>
      {auth.status}:{auth.user?.login ?? "none"}
    </p>
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("clears authenticated state when an API request reports a stale session", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ login: "alice" }), { status: 200 }),
    )
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ error: "invalid_session", detail: "invalid_session" }),
        { status: 401, headers: { "X-Ragger-Session-Invalid": "1" } },
      ),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ items: [] }), { status: 200 }),
    );
  vi.stubGlobal("fetch", fetchMock);
  render(<SessionProbe />);
  await screen.findByText("authenticated:alice");

  await fetchJson("/v1/conversations");

  await waitFor(() => expect(screen.getByText("anonymous:none")).toBeTruthy());
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

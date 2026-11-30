import { afterEach, describe, expect, it } from "vitest";
import {
  readSearchFeedback,
  saveSearchFeedback,
  SEARCH_FEEDBACK_STORAGE_KEY,
} from "./searchFeedbackStorage";

afterEach(() => {
  localStorage.clear();
});

describe("searchFeedback storage", () => {
  it("returns null when nothing saved for trace", () => {
    expect(readSearchFeedback("tr_empty")).toBeNull();
  });

  it("saves and reads vote by trace_id", () => {
    saveSearchFeedback({
      trace_id: "tr_a",
      query: "pytanie",
      vote: "up",
    });
    expect(readSearchFeedback("tr_a")).toBe("up");
    saveSearchFeedback({
      trace_id: "tr_a",
      query: "pytanie",
      vote: "down",
    });
    expect(readSearchFeedback("tr_a")).toBe("down");
  });

  it("stores JSON array under stable key", () => {
    saveSearchFeedback({
      trace_id: "tr_b",
      query: "q",
      vote: "down",
    });
    const raw = localStorage.getItem(SEARCH_FEEDBACK_STORAGE_KEY);
    expect(raw).toBeTruthy();
    const rows = JSON.parse(String(raw)) as Array<{ trace_id: string }>;
    expect(rows[0]?.trace_id).toBe("tr_b");
  });
});

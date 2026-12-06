import { beforeEach, expect, it } from "vitest";
import { readDetailsOpen, writeDetailsOpen } from "./detailsStorage";

beforeEach(() => {
  localStorage.clear();
});

it("defaults to closed and persists open state", () => {
  expect(readDetailsOpen("search.funnel")).toBe(false);
  writeDetailsOpen("search.funnel", true);
  expect(readDetailsOpen("search.funnel")).toBe(true);
  writeDetailsOpen("search.funnel", false);
  expect(readDetailsOpen("search.funnel")).toBe(false);
});

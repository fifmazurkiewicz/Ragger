import { describe, expect, it } from "vitest";
import { documentPlacementLabel } from "./documentPlacementLabel";

describe("documentPlacementLabel", () => {
  it("labels empty group_ids as private catalog", () => {
    expect(documentPlacementLabel({ owner_id: "user:1", group_ids: [] })).toBe(
      "Mój katalog",
    );
  });

  it("resolves group names when provided", () => {
    expect(
      documentPlacementLabel(
        { owner_id: "user:1", group_ids: ["g1"] },
        { g1: "Bank PKO" },
      ),
    ).toBe("Grupa: Bank PKO");
  });
});

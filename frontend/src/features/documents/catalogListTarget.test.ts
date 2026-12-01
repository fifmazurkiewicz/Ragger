import { describe, expect, it } from "vitest";
import {
  catalogListTargetAfterUpload,
  catalogListTargetQuery,
} from "./catalogListTarget";

describe("catalogListTarget", () => {
  it("maps UI filter to API query param", () => {
    expect(catalogListTargetQuery("all")).toBeUndefined();
    expect(catalogListTargetQuery("my")).toBe("my");
    expect(catalogListTargetQuery("group")).toBe("group");
  });

  it("aligns list filter with upload destination", () => {
    expect(catalogListTargetAfterUpload("private")).toBe("my");
    expect(catalogListTargetAfterUpload("group")).toBe("group");
  });
});

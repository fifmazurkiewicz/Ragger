import { describe, expect, it } from "vitest";
import { newUploadIdempotencyKey } from "./uploadIdempotencyKey";

describe("newUploadIdempotencyKey", () => {
  it("returns distinct UUIDs", () => {
    const a = newUploadIdempotencyKey();
    const b = newUploadIdempotencyKey();
    expect(a).not.toBe(b);
    expect(a).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
    );
  });
});

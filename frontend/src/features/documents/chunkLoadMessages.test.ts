import { describe, expect, it } from "vitest";
import { HttpError } from "../../api/http";
import { chunksLoadIssueFromError } from "./chunkLoadMessages";

describe("chunksLoadIssueFromError", () => {
  it("maps document_in_trash to kosz message", () => {
    const err = new HttpError("conflict", 409, {
      error: "document_in_trash",
      detail: "document is in trash",
    });
    expect(chunksLoadIssueFromError(err)).toEqual({
      issue: "in_trash",
      message: expect.stringContaining("koszu"),
    });
  });

  it("maps document_not_ready to ingest pending", () => {
    const err = new HttpError("conflict", 409, {
      error: "document_not_ready",
      detail: "not ready",
    });
    expect(chunksLoadIssueFromError(err)).toMatchObject({
      issue: "pending_ingest",
    });
  });
});

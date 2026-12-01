import { describe, expect, it } from "vitest";
import {
  hasRaggerSessionCookie,
  shouldAttachDevApiKeyBearer,
} from "./proxyBearer";

describe("proxyBearer", () => {
  it("detects ragger_session cookie", () => {
    expect(hasRaggerSessionCookie(undefined)).toBe(false);
    expect(hasRaggerSessionCookie("other=1")).toBe(false);
    expect(hasRaggerSessionCookie("ragger_session=abc")).toBe(true);
    expect(
      hasRaggerSessionCookie("foo=bar; ragger_session=token; baz=qux"),
    ).toBe(true);
  });

  it("skips Bearer when session cookie is present", () => {
    expect(
      shouldAttachDevApiKeyBearer({
        apiKey: "rgr_key",
        authorizationHeader: undefined,
        cookieHeader: "ragger_session=tok",
      }),
    ).toBe(false);
  });

  it("attaches Bearer for anonymous dev proxy calls", () => {
    expect(
      shouldAttachDevApiKeyBearer({
        apiKey: "rgr_key",
        authorizationHeader: undefined,
        cookieHeader: undefined,
      }),
    ).toBe(true);
    expect(
      shouldAttachDevApiKeyBearer({
        apiKey: "rgr_key",
        authorizationHeader: "Bearer custom",
        cookieHeader: undefined,
      }),
    ).toBe(false);
  });
});

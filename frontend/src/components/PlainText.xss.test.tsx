import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PlainText } from "./PlainText";

const HOSTILE = [
  '<img src=x onerror="window.__xss=1">',
  "<script>window.__xss=1</script>",
  '<a href="javascript:window.__xss=1">klik</a>',
  "<svg onload=window.__xss=1>",
];

describe("treść z PDF jest renderowana jako tekst (RG-xss-csp)", () => {
  it.each(HOSTILE)("wrogi HTML nie tworzy elementów: %s", (payload) => {
    const { container } = render(<PlainText text={payload} />);
    const p = container.querySelector("p");
    expect(p?.textContent).toBe(payload);
    expect(p?.children.length).toBe(0);
    expect(container.querySelector("script, img, svg, a")).toBeNull();
    expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
  });
});

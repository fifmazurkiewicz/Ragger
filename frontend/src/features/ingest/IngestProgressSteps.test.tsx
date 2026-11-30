import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { IngestProgressSteps } from "./IngestProgressSteps";

afterEach(() => cleanup());

describe("IngestProgressSteps", () => {
  it("marks indexing as current step", () => {
    render(<IngestProgressSteps status="indexing" />);
    expect(screen.getByText("Indeksowanie").getAttribute("aria-current")).toBe(
      "step",
    );
  });
});

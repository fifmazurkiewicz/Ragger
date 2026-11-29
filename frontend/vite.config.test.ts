import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const frontendDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(frontendDir, "..");

describe("VITE_MOCK_API gating (source files)", () => {
  it("enables mock only with explicit VITE_MOCK_API=1 in vite.config.ts", () => {
    const viteConfig = readFileSync(
      resolve(frontendDir, "vite.config.ts"),
      "utf8",
    );
    expect(viteConfig).toMatch(/VITE_MOCK_API\s*===\s*["']1["']/);
    expect(viteConfig).toMatch(
      /useMockApi\s*\?\s*\[mockApiPlugin\(\)\]\s*:\s*\[\]/,
    );
  });

  it("disables mock in docker-compose frontend service", () => {
    const compose = readFileSync(
      resolve(repoRoot, "docker-compose.yml"),
      "utf8",
    );
    expect(compose).toMatch(/VITE_MOCK_API:\s*["']0["']/);
  });
});

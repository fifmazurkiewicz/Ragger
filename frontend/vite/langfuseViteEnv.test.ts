import { describe, expect, it } from "vitest";
import { mirrorLangfuseViteEnv } from "./langfuseViteEnv";

describe("mirrorLangfuseViteEnv", () => {
  it("mirrors LANGFUSE_* when VITE_ keys are empty", () => {
    const target: {
      VITE_LANGFUSE_PUBLIC_KEY?: string;
      VITE_LANGFUSE_BASE_URL?: string;
    } = {};
    mirrorLangfuseViteEnv(
      {
        LANGFUSE_PUBLIC_KEY: "pk-from-root",
        LANGFUSE_BASE_URL: "https://us.cloud.langfuse.com",
      },
      target,
    );
    expect(target.VITE_LANGFUSE_PUBLIC_KEY).toBe("pk-from-root");
    expect(target.VITE_LANGFUSE_BASE_URL).toBe("https://us.cloud.langfuse.com");
  });

  it("keeps explicit VITE_ values", () => {
    const target = {
      VITE_LANGFUSE_PUBLIC_KEY: "pk-vite",
      VITE_LANGFUSE_BASE_URL: "https://cloud.langfuse.com",
    };
    mirrorLangfuseViteEnv(
      {
        LANGFUSE_PUBLIC_KEY: "pk-backend",
        LANGFUSE_BASE_URL: "https://other.example",
      },
      target,
    );
    expect(target.VITE_LANGFUSE_PUBLIC_KEY).toBe("pk-vite");
    expect(target.VITE_LANGFUSE_BASE_URL).toBe("https://cloud.langfuse.com");
  });
});

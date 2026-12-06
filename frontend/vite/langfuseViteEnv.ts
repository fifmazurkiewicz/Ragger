import { loadEnv } from "vite";

type LangfuseViteTarget = {
  VITE_LANGFUSE_PUBLIC_KEY?: string;
  VITE_LANGFUSE_BASE_URL?: string;
};

/**
 * Compose maps LANGFUSE_* → VITE_LANGFUSE_* for the playground link.
 * Local `npm run dev` should do the same from the repo-root `.env`.
 */
export function mirrorLangfuseViteEnv(
  fileEnv: Record<string, string | undefined>,
  target: LangfuseViteTarget,
): void {
  if (!target.VITE_LANGFUSE_PUBLIC_KEY?.trim()) {
    const key =
      fileEnv.VITE_LANGFUSE_PUBLIC_KEY?.trim() ||
      fileEnv.LANGFUSE_PUBLIC_KEY?.trim() ||
      "";
    if (key) target.VITE_LANGFUSE_PUBLIC_KEY = key;
  }
  if (!target.VITE_LANGFUSE_BASE_URL?.trim()) {
    const base =
      fileEnv.VITE_LANGFUSE_BASE_URL?.trim() ||
      fileEnv.LANGFUSE_BASE_URL?.trim() ||
      "";
    if (base) target.VITE_LANGFUSE_BASE_URL = base;
  }
}

export function applyLangfuseViteEnv(repoRoot: string, mode: string): void {
  mirrorLangfuseViteEnv(loadEnv(mode, repoRoot, ""), process.env);
}

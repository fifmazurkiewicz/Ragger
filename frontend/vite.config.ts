import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const rootDir = path.dirname(fileURLToPath(import.meta.url));
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { mockApiPlugin } from "./vite/mockApiPlugin";
import { shouldAttachDevApiKeyBearer } from "./vite/proxyBearer";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const qdrant = process.env.QDRANT_URL ?? "http://127.0.0.1:6333";
const apiKey = process.env.RAGGER_API_KEY?.trim() ?? "";
/** Mock search tylko po jawnym VITE_MOCK_API=1 (dev bez backendu). */
const useMockApi = process.env.VITE_MOCK_API === "1";

export default defineConfig({
  plugins: [react(), tailwindcss(), ...(useMockApi ? [mockApiPlugin()] : [])],
  server: {
    fs: { allow: [path.resolve(rootDir, "..")] },
    port: 5173,
    strictPort: true,
    proxy: {
      "/health": backend,
      "/v1": {
        target: backend,
        configure: (proxy) => {
          proxy.on("proxyReq", (proxyReq, req) => {
            const authorization = proxyReq.getHeader("authorization");
            const authorizationHeader =
              authorization === undefined || typeof authorization === "number"
                ? undefined
                : authorization;
            if (
              shouldAttachDevApiKeyBearer({
                apiKey,
                authorizationHeader,
                cookieHeader: req.headers.cookie,
              })
            ) {
              proxyReq.setHeader("authorization", `Bearer ${apiKey}`);
            }
          });
        },
      },
      "/qdrant": {
        target: qdrant,
        rewrite: (path) => path.replace(/^\/qdrant/, ""),
      },
    },
  },
  test: { environment: "jsdom" },
});

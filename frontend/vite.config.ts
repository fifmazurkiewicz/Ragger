import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { mockApiPlugin } from "./vite/mockApiPlugin";

const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
/** Mock search tylko po jawnym VITE_MOCK_API=1 (dev bez backendu). */
const useMockApi = process.env.VITE_MOCK_API === "1";

export default defineConfig({
  plugins: [react(), tailwindcss(), ...(useMockApi ? [mockApiPlugin()] : [])],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/health": backend,
      "/v1": backend,
    },
  },
  test: { environment: "jsdom" },
});

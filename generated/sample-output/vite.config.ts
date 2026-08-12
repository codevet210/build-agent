import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
  optimizeDeps: {
    // src/mocks/server.ts is test-only. Without this the dep scanner finds it
    // and fails trying to pre-bundle Node-only msw/node for the browser.
    exclude: ["msw/node"],
  },
});

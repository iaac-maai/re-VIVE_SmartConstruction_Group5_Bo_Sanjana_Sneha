/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The pipeline server (Bo/server) runs on :8000; the dev server forwards /api to it.
export default defineConfig({
  plugins: [react()],
  // npm run build:share: relative paths, so the build works from any folder (e.g. a Claude artifact)
  base: process.env.VITE_SHARE === "1" ? "./" : "/",
  // three.js (~950 kB) is its own chunk and only loads when a project is opened
  build: { chunkSizeWarningLimit: 1100 },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});

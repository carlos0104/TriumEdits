/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // The browser only talks to our API; provider keys never reach the frontend.
    // changeOrigin stays false so the API sees the page's own host and its
    // cross-origin guard (backend/app/asgi.py) accepts same-origin requests.
    proxy: { "/api": { target: "http://127.0.0.1:8080", changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
  },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * Stockfish's multi-threaded WASM build needs `SharedArrayBuffer`, which the
 * browser only exposes on cross-origin isolated pages. These two headers turn
 * isolation on; without them the engine silently falls back to the (slower)
 * single-threaded build. In production nginx sends them (nginx.conf).
 */
const crossOriginIsolation = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
};

// In development Vite serves the interface on 5175 and relays /api to Django (8030):
// one origin for the browser, so no CORS. `changeOrigin: false`: Django must see the
// host of the page (localhost:5175), which it compares to the origin for the CSRF
// protection. In production nginx plays this part.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5175,
    headers: crossOriginIsolation,
    proxy: {
      "/api": {
        // Override when the backend listens elsewhere: API_TARGET=http://host:port
        target: process.env.API_TARGET ?? "http://localhost:8030",
        changeOrigin: false,
      },
    },
  },
  preview: {
    headers: crossOriginIsolation,
  },
});

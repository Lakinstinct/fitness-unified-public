import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base: "./" keeps the built bundle portable: the same dist/ is served by the
// web server and loaded by the Capacitor shell, which cannot use absolute paths.
export default defineConfig({
  plugins: [react()],
  base: "./",
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8080",
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
});

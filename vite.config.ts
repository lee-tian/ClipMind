import { defineConfig } from "vite";
import { resolve } from "path";

export default defineConfig({
  root: "frontend",
  clearScreen: false,
  server: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
    watch: {
      ignored: ["**/src-tauri/**"],
    },
  },
  build: {
    outDir: "../dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(__dirname, "frontend/index.html"),
        settings: resolve(__dirname, "frontend/settings.html"),
      },
    },
  },
});

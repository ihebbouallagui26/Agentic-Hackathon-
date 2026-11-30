import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Le serveur FastAPI (port 8000) reste la source de l'API, des pages historiques et des fichiers /static.
// En développement, Vite (port 5173) sert l'application React et transmet le reste à FastAPI.
const API = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": API,
      "/carte/chatbot": API,
      "/static": API,
      "/voix": API,
      "/robots.txt": API,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    chunkSizeWarningLimit: 1600,
  },
});

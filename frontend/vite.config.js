import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 5175 et 8002 : StockMaster utilise 5173 et 8000, ClientFlow 5174 et 8001. Les trois peuvent tourner ensemble
export default defineConfig({
  plugins: [react()],
  preview: { port: 5175, strictPort: true },
  server: {
    port: 5175,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8002" },
  },
});

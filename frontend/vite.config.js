import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Port 3000 matches the backend's default ALLOWED_ORIGINS.
  server: { port: 3000, strictPort: true },
  preview: { port: 3000, strictPort: true },
});

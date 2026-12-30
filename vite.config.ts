import { defineConfig } from "vite";

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    watch: {
      ignored: ["**/games/hopdash/.godot/**", "**/games/hopdash/export/**"],
    },
  },
  preview: {
    port: 4173,
    strictPort: true,
  },
});

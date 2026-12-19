import tailwind from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  server: { cors: false },
  preview: { cors: false },
  plugins: [
    tailwind(),
    {
      name: "blinkbridge-local-api",
      async configureServer(server) {
        const { createApi } = await import("./api");
        server.middlewares.use(createApi());
      },
    },
  ],
});

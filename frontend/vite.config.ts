import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Two bundles from one source tree: `--mode admin` (teacher window) and `--mode student` (phones).
// Each lands in dist/<mode>/ under its own URL prefix so one server can host both without clashes.
function entryAsIndex(mode: string): Plugin {
  const page = `${mode}.html`;
  return {
    name: "examguard-entry-as-index",
    enforce: "post",
    generateBundle(_options, bundle) {
      const html = bundle[page];
      if (html) html.fileName = "index.html";
    },
    configureServer(server) {
      server.middlewares.use((req: { url?: string }, _res: unknown, next: () => void) => {
        const path = (req.url ?? "/").split("?")[0] ?? "/";
        if (!path.startsWith("/@") && !path.startsWith("/src/") && !path.startsWith("/node_modules/")
          && !path.startsWith("/api/") && !path.startsWith("/ws/") && !path.includes(".")) {
          req.url = `/${page}`;
        }
        next();
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const surface = mode === "student" ? "student" : "admin";
  const serverPort = surface === "student" ? 8000 : 8001;
  return {
    plugins: [react(), tailwindcss(), entryAsIndex(surface)],
    base: `/${surface}/`,
    build: {
      outDir: `dist/${surface}`,
      emptyOutDir: true,
      rollupOptions: { input: `${surface}.html` },
    },
    server: {
      host: surface === "student" ? "0.0.0.0" : "127.0.0.1",
      port: surface === "student" ? 5174 : 5173,
      proxy: {
        "/api": { target: `http://127.0.0.1:${serverPort}`, changeOrigin: true },
        "/ws": { target: `ws://127.0.0.1:${serverPort}`, ws: true },
      },
    },
  };
});

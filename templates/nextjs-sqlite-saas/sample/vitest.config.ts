import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// `server-only` deliberately throws when imported outside a React Server
// Component, so plain-node tests cannot import src/lib/*.ts as-is. The
// alias below swaps it for an empty module in tests only. In the real app
// the import stays live, and a client component importing the lib fails
// the build — which is the whole point (see CLAUDE.md).
export default defineConfig({
  test: { environment: "node" },
  resolve: {
    alias: {
      // tsconfig paths are not picked up by Vitest; mirror them here.
      "@": fileURLToPath(new URL("./src", import.meta.url)),
      "server-only": fileURLToPath(new URL("./tests/__mocks__/server-only.ts", import.meta.url)),
    },
  },
});

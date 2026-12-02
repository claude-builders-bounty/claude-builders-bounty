import { defineConfig } from "drizzle-kit";

// Single source of truth: src/db/schema.ts. Migrations are generated from
// it, never hand-edited after they are applied (see CLAUDE.md).
export default defineConfig({
  schema: "./src/db/schema.ts",
  out: "./src/db/migrations",
  dialect: "sqlite",
  dbCredentials: { url: process.env.DATABASE_URL ?? "./data/app.db" },
});

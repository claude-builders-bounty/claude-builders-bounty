import Database from "better-sqlite3";
import { env } from "../env";

/**
 * Singleton better-sqlite3 connection (CLAUDE.md §6).
 * Cached on globalThis so Next.js dev hot-reload does not leak handles.
 */
function openDb(): Database.Database {
  const db = new Database(env.DATABASE_PATH);
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  return db;
}

const globalForDb = globalThis as unknown as { __saasDb?: Database.Database };

export const db: Database.Database = globalForDb.__saasDb ?? openDb();

if (process.env.NODE_ENV !== "production") {
  globalForDb.__saasDb = db;
}

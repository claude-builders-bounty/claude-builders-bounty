import Database from "better-sqlite3";
import { drizzle } from "drizzle-orm/better-sqlite3";
import * as schema from "./schema";

// ---------------------------------------------------------------------------
// The ONLY place a database connection is opened. Import `db` from here and
// nowhere else. Never `new Database()` in a route, action or component.
// Pragmas are set on open, every time, in this order:
//   WAL so readers never block the single writer;
//   foreign_keys so SQLite actually enforces the references in schema.ts;
//   busy_timeout so a brief write lock retries instead of failing;
//   synchronous = NORMAL: safe with WAL, much faster than FULL.
// ---------------------------------------------------------------------------

function openDatabase() {
  const url = process.env.DATABASE_URL ?? "./data/app.db";
  const sqlite = new Database(url);
  sqlite.pragma("journal_mode = WAL");
  sqlite.pragma("foreign_keys = ON");
  sqlite.pragma("busy_timeout = 5000");
  sqlite.pragma("synchronous = NORMAL");
  return drizzle(sqlite, { schema });
}

// Module-level singleton: one connection per server process. better-sqlite3
// is synchronous and single-writer, so a second connection would only
// create lock contention with itself.
export const db = openDatabase();

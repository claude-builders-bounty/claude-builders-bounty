import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import Database from "better-sqlite3";

import { env } from "../lib/env.ts";

let db: Database.Database | undefined;

// The only place a SQLite connection is opened. Pragmas are per-connection,
// so they are set exactly once here:
//   WAL             — readers don't block the writer (and vice versa)
//   foreign_keys=ON — SQLite ships this OFF; enforce FKs on every connection
//   busy_timeout    — wait on write locks instead of throwing SQLITE_BUSY
export function getDb(): Database.Database {
  if (!db) {
    mkdirSync(dirname(env.DATABASE_PATH), { recursive: true });
    db = new Database(env.DATABASE_PATH);
    db.pragma("journal_mode = WAL");
    db.pragma("foreign_keys = ON");
    db.pragma("busy_timeout = 5000");
  }
  return db;
}
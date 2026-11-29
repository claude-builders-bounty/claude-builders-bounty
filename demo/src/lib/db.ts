// The ONLY file that imports better-sqlite3 (CLAUDE.md §2 rule 3, §4).
import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";
import { env } from "./env";

let db: Database.Database | null = null;

export function getDb(): Database.Database {
  if (db) return db;
  const dir = path.dirname(env.DATABASE_PATH);
  fs.mkdirSync(dir, { recursive: true });
  db = new Database(env.DATABASE_PATH);
  // CLAUDE.md §4 rule 7 + 8: foreign keys ON, WAL mode on every connection.
  db.pragma("foreign_keys = ON");
  db.pragma("journal_mode = WAL");
  return db;
}

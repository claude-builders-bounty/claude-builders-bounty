import Database from "better-sqlite3";
import { env } from "../env";

function openDb(): Database.Database {
  const db = new Database(env.DATABASE_PATH, { fileMustExist: true, timeout: 5000 });
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  return db;
}

// Reuse the connection across development hot reloads.
const cache = globalThis as typeof globalThis & { __saasDb?: Database.Database };
export const db = cache.__saasDb ?? openDb();
if (env.NODE_ENV === "development") cache.__saasDb = db;

// Dev-only seed data. Never runs in production (CLAUDE.md §4.9).
import Database from "better-sqlite3";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dbPath = process.env.DATABASE_PATH || path.join(root, "db", "app.db");

if (process.env.NODE_ENV === "production") {
  console.error("seed: refused in production");
  process.exit(1);
}

const db = new Database(dbPath);
db.pragma("foreign_keys = ON");
const insert = db.prepare("INSERT INTO notes (title, body) VALUES (?, ?)");
const rows = [
  ["Welcome", "This note was created by db/seed.ts for development only."],
  ["CLAUDE.md demo", "Paste CLAUDE.md at the project root and run npm run dev."],
];
for (const [title, body] of rows) insert.run(title, body);
console.log(`seed: inserted ${rows.length} notes`);
db.close();

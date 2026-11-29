// Applies pending migrations in db/migrations/ in order, each inside one
// transaction (CLAUDE.md §4.3). Backs up app.db first (CLAUDE.md §4.10).
import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dbPath = process.env.DATABASE_PATH || path.join(root, "db", "app.db");
const migDir = path.join(root, "db", "migrations");

if (fs.existsSync(dbPath)) {
  const bak = `${dbPath}.${new Date().toISOString().replace(/[:.]/g, "-")}.bak`;
  fs.copyFileSync(dbPath, bak);
  console.log(`backup: ${bak}`);
}

const db = new Database(dbPath);
db.pragma("foreign_keys = ON");
db.pragma("journal_mode = WAL");
db.exec(
  `CREATE TABLE IF NOT EXISTS schema_migrations (
     version TEXT PRIMARY KEY,
     applied_at TEXT NOT NULL DEFAULT (datetime('now'))
   )`,
);
const applied = new Set(
  db.prepare("SELECT version FROM schema_migrations").all().map((r) => r.version),
);

const files = fs
  .readdirSync(migDir)
  .filter((f) => /^\d{3}_[a-z0-9_]+\.sql$/.test(f))
  .sort();

let count = 0;
for (const file of files) {
  const version = file.replace(".sql", "");
  if (applied.has(version)) continue;
  const sql = fs.readFileSync(path.join(migDir, file), "utf8");
  const run = db.transaction(() => {
    db.exec(sql);
    db.prepare("INSERT INTO schema_migrations (version) VALUES (?)").run(version);
  });
  run();
  count++;
  console.log(`applied: ${file}`);
}
console.log(count === 0 ? "migrations: up to date" : `migrations: applied ${count}`);
db.close();

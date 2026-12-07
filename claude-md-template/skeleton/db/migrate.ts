import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import type Database from "better-sqlite3";

const PROJECT_ROOT = fileURLToPath(new URL("..", import.meta.url));

// Default migration directory, resolved from this file so the runner works
// regardless of the process cwd.
export const MIGRATIONS_DIR = join(PROJECT_ROOT, "migrations");

const NAME_RE = /^\d{4}_[a-z0-9_]+\.sql$/;

// Applies every not-yet-applied migrations/NNNN_slug.sql in filename order,
// each inside one transaction, recording it in _migrations. Returns the
// number of migrations applied (0 when already up to date). A pure function
// of its arguments — scripts/ and tests/ both call it, no subprocess needed.
export function runMigrations(db: Database.Database, dir: string = MIGRATIONS_DIR): number {
  db.exec(`
    CREATE TABLE IF NOT EXISTS _migrations (
      name       TEXT PRIMARY KEY,
      applied_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
  `);

  const applied = new Set(
    (db.prepare("SELECT name FROM _migrations").all() as { name: string }[]).map((r) => r.name),
  );

  const files = readdirSync(dir)
    .filter((f) => f.endsWith(".sql"))
    .sort();

  for (const f of files) {
    if (!NAME_RE.test(f)) {
      throw new Error(`Bad migration name "${f}" — expected NNNN_slug.sql (4-digit prefix).`);
    }
  }

  let count = 0;
  for (const file of files) {
    if (applied.has(file)) continue;
    const sql = readFileSync(join(dir, file), "utf8");
    db.transaction(() => {
      db.exec(sql);
      db.prepare("INSERT INTO _migrations (name) VALUES (?)").run(file);
    })();
    console.log(`applied ${file}`);
    count += 1;
  }
  return count;
}
#!/usr/bin/env node
/**
 * Migration runner (CLAUDE.md §5).
 *
 * - Applies every `migrations/NNNN_*.sql` file not yet recorded in
 *   `_migrations`, in lexicographic (= numeric) order.
 * - Each file runs inside one transaction: no half-applied schema.
 * - Exports `applyMigrations(db, migrationsDir)` so tests can run the real
 *   SQL against an in-memory database.
 *
 * Usage:  node scripts/migrate.mjs [--db <path>] [--reset]
 *         --reset deletes the DB file first (dev convenience; npm run db:reset)
 * Env:    DATABASE_PATH (default ./data/app.db)
 */
import { mkdirSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import Database from "better-sqlite3";

const root = dirname(dirname(fileURLToPath(import.meta.url)));

export function applyMigrations(db, migrationsDir = join(root, "migrations")) {
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");

  db.exec(
    `CREATE TABLE IF NOT EXISTS _migrations (
       name TEXT PRIMARY KEY,
       applied_at TEXT NOT NULL
     )`,
  );

  const applied = new Set(
    db.prepare("SELECT name FROM _migrations").all().map((row) => row.name),
  );

  const pending = readdirSync(migrationsDir)
    .filter((name) => name.endsWith(".sql"))
    .sort();

  let ran = 0;
  for (const name of pending) {
    if (applied.has(name)) continue;
    const sql = readFileSync(join(migrationsDir, name), "utf8");
    const runInTransaction = db.transaction(() => {
      db.exec(sql);
      db.prepare("INSERT INTO _migrations (name, applied_at) VALUES (?, ?)").run(
        name,
        new Date().toISOString(),
      );
    });
    runInTransaction();
    ran += 1;
    console.log(`applied ${name}`);
  }
  if (ran === 0) console.log("already up to date");
  return ran;
}

function main() {
  const argIndex = process.argv.indexOf("--db");
  const dbPath =
    (argIndex !== -1 && process.argv[argIndex + 1]) ||
    process.env.DATABASE_PATH ||
    join(root, "data", "app.db");

  if (process.argv.includes("--reset")) {
    rmSync(dbPath, { force: true });
    rmSync(dbPath + "-wal", { force: true });
    rmSync(dbPath + "-shm", { force: true });
    console.log("reset: removed " + dbPath);
  }

  mkdirSync(dirname(dbPath), { recursive: true });
  const db = new Database(dbPath);
  try {
    applyMigrations(db);
  } finally {
    db.close();
  }
}

const invokedPath = process.argv[1] ? fileURLToPath(import.meta.url) : null;
if (process.argv[1] && invokedPath === process.argv[1].normalize()) {
  main();
}

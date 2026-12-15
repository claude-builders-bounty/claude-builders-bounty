import { mkdirSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import Database from "better-sqlite3";
import { loadCliEnv } from "./cli-env.mjs";

export function applyMigrations(db, dir = join(process.cwd(), "migrations")) {
  const files = readdirSync(dir).filter((name) => /\.sql$/i.test(name)).sort();
  for (const [i, name] of files.entries()) {
    if (!/^\d{4}_[a-z][a-z0-9]*(?:_[a-z0-9]+)*\.sql$/.test(name)) {
      throw new Error(`Invalid migration name: ${name}`);
    }
    if (files[i - 1]?.slice(0, 4) === name.slice(0, 4)) {
      throw new Error(`Duplicate migration number: ${name}`);
    }
  }

  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  db.exec(`CREATE TABLE IF NOT EXISTS _migrations (
    name TEXT PRIMARY KEY NOT NULL,
    applied_at TEXT NOT NULL
  )`);

  const applied = db.prepare("SELECT name FROM _migrations WHERE name GLOB ?").pluck();
  const record = db.prepare("INSERT INTO _migrations (name, applied_at) VALUES (?, ?)");
  const apply = db.transaction((name, sql) => {
    // The IMMEDIATE write lock must cover the check as well as both writes.
    const previous = applied.all(name.slice(0, 4) + "_*");
    const conflict = previous.find((entry) => entry !== name);
    if (conflict) {
      throw new Error(`Duplicate migration number: ${name} was already applied as ${conflict}`);
    }
    if (previous.length) return 0;
    db.exec(sql);
    record.run(name, new Date().toISOString());
    return 1;
  });

  let count = 0;
  for (const name of files) {
    const sql = readFileSync(join(dir, name), "utf8");
    count += apply.immediate(name, sql);
  }
  return count;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.length !== 2) throw new Error("db:migrate accepts no flags. Reset is disabled.");
  const { DATABASE_PATH } = await loadCliEnv();
  mkdirSync(dirname(DATABASE_PATH), { recursive: true });
  const db = new Database(DATABASE_PATH, { timeout: 5000 });
  try {
    console.log(`Applied ${applyMigrations(db)} migration(s)`);
  } finally {
    db.close();
  }
}

import { lstatSync } from "node:fs";
import { basename, dirname, resolve } from "node:path";
import Database from "better-sqlite3";
import { loadCliEnv } from "./cli-env.mjs";

const { NODE_ENV, DATABASE_PATH } = await loadCliEnv();
const data = resolve("data");
if (NODE_ENV !== "development" || process.argv.length !== 3 || process.argv[2] !== "--demo") {
  throw new Error("Seed requires development mode and an explicit --demo flag");
}
if (dirname(DATABASE_PATH) !== data || !/^[\w-]+\.db$/.test(basename(DATABASE_PATH))
    || !lstatSync(data).isDirectory() || !lstatSync(DATABASE_PATH).isFile()
    || lstatSync(DATABASE_PATH).nlink !== 1) {
  throw new Error("Seed requires a regular, unlinked local file under data/");
}

const db = new Database(DATABASE_PATH, { fileMustExist: true, timeout: 5000 });
try {
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  const userId = "6a78fa06-7db4-4d3b-9561-c5c8acbe487e";
  const projectId = "14e6031d-1636-446c-822b-e186e9727de3";
  const now = new Date().toISOString();
  db.transaction(() => {
    db.prepare(`INSERT INTO users (id, email, created_at) VALUES (?, ?, ?)
                ON CONFLICT (id) DO NOTHING`).run(userId, "demo@example.com", now);
    db.prepare(`INSERT INTO projects (id, name, user_id, created_at) VALUES (?, ?, ?, ?)
                ON CONFLICT (id) DO NOTHING`).run(projectId, "Demo project", userId, now);
  }).immediate();
  console.log("Demo seed complete");
} finally {
  db.close();
}

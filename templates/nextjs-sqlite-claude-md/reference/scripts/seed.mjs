#!/usr/bin/env node
/**
 * Dev seed (CLAUDE.md §3): demo data only — never run against prod.
 * Idempotent: re-running updates the same rows instead of failing.
 */
import Database from "better-sqlite3";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";

const dbPath = process.env.DATABASE_PATH || join(process.cwd(), "data", "app.db");
mkdirSync(dirname(dbPath), { recursive: true });

const db = new Database(dbPath);
db.pragma("foreign_keys = ON");

const now = new Date().toISOString();

db.prepare(
  `INSERT INTO users (id, email, created_at) VALUES (?, ?, ?)
   ON CONFLICT (id) DO UPDATE SET email = excluded.email`,
).run("u-demo", "demo@example.com", now);

db.prepare(
  `INSERT INTO projects (id, name, owner_email, created_at) VALUES (?, ?, ?, ?)
   ON CONFLICT (id) DO UPDATE SET name = excluded.name`,
).run("p-demo", "Demo project", "demo@example.com", now);

console.log("seeded demo user + project");
db.close();

import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import Database from "better-sqlite3";

import { runMigrations } from "../db/migrate.ts";

test("migrations apply in filename order, once each", () => {
  const dir = mkdtempSync(join(tmpdir(), "migrate-order-"));
  writeFileSync(join(dir, "0001_create_log.sql"), "CREATE TABLE log (entry TEXT NOT NULL);");
  writeFileSync(join(dir, "0002_insert_log.sql"), "INSERT INTO log (entry) VALUES ('second');");
  // If ordering were wrong, 0002 would fail: no log table yet.
  const db = new Database(":memory:");

  assert.equal(runMigrations(db, dir), 2);
  const rows = db.prepare("SELECT entry FROM log").all() as { entry: string }[];
  assert.deepEqual(rows, [{ entry: "second" }]);

  // Idempotent: a second pass applies nothing.
  assert.equal(runMigrations(db, dir), 0);
  rmSync(dir, { recursive: true, force: true });
});

test("the repo's migrations apply cleanly and are idempotent", () => {
  const db = new Database(":memory:");

  assert.ok(runMigrations(db) >= 1);
  assert.equal(runMigrations(db), 0);

  const tables = (
    db.prepare("SELECT name FROM sqlite_master WHERE type = 'table'").all() as { name: string }[]
  ).map((r) => r.name);
  for (const t of ["_migrations", "users", "projects", "sessions"]) {
    assert.ok(tables.includes(t), `missing table: ${t}`);
  }
});

test("foreign keys are enforced", () => {
  const db = new Database(":memory:");
  db.pragma("foreign_keys = ON");
  runMigrations(db);

  assert.throws(() => {
    db.prepare("INSERT INTO projects (user_id, name) VALUES (999, 'orphan')").run();
  });
});
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";

// Exercise the actual fenced example that a developer copies from CLAUDE.md.
const guide = readFileSync(new URL("../CLAUDE.md", import.meta.url), "utf8");
const migration = guide.match(/^```sql\r?\n(CREATE TABLE projects [\s\S]*?)\r?\n```/m)?.[1];
assert.ok(migration, "Missing projects migration in CLAUDE.md");

function setup(t) {
  const db = new DatabaseSync(":memory:");
  t.after(() => db.close());
  db.exec(`
    PRAGMA foreign_keys = ON;
    CREATE TABLE users (id TEXT NOT NULL PRIMARY KEY);
    INSERT INTO users VALUES ('a'), ('b');
  `);
  db.exec(migration);
  const add = db.prepare("INSERT INTO projects (id, owner_id, name, slug) VALUES (?, ?, 'Demo', ?)");
  return { db, insert: (...args) => add.run(...args) };
}

test("project IDs must be present and globally unique", (t) => {
  const { insert } = setup(t);
  assert.throws(() => insert(null, "a", "first"), /NOT NULL constraint failed: projects.id/);
  insert("p1", "a", "first");
  assert.throws(() => insert("p1", "b", "second"), /UNIQUE constraint failed: projects.id/);
});

test("a duplicate slug conflicts only within the same owner", (t) => {
  const { insert } = setup(t);
  insert("p1", "a", "demo");
  insert("p2", "b", "demo");
  assert.throws(() => insert("p3", "a", "demo"), /UNIQUE constraint failed: projects.owner_id, projects.slug/);
});

test("projects require a valid owner and cascade only for that owner", (t) => {
  const { db, insert } = setup(t);
  assert.throws(() => insert("p0", null, "demo"), /NOT NULL constraint failed: projects.owner_id/);
  assert.throws(() => insert("p0", "unknown", "demo"), /FOREIGN KEY constraint failed/);
  insert("p1", "a", "demo");
  insert("p2", "b", "demo");
  db.exec("DELETE FROM users WHERE id = 'a'");
  assert.deepEqual(db.prepare("SELECT id FROM projects").all().map(row => row.id), ["p2"]);
});

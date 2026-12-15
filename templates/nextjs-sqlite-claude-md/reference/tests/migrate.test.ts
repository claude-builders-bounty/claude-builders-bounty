import { mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import Database from "better-sqlite3";
import { afterEach, expect, it, vi } from "vitest";
import { applyMigrations } from "../scripts/migrate.mjs";
import { projectsForSession } from "../lib/db/queries/projects";

// Replace only the connection. SQL and queries below are the ones used by the app.
const fixture = vi.hoisted(() => ({ db: undefined as Database.Database | undefined }));
vi.mock("../lib/db/index", () => ({ get db() { return fixture.db; } }));

const migrations = join(process.cwd(), "migrations");
function freshDb() {
  const db = fixture.db = new Database(":memory:");
  applyMigrations(db, migrations);
  return db;
}

afterEach(() => { fixture.db?.close(); });

it("applies the real schema once and records every SQL file in order", () => {
  const db = freshDb();
  expect(db.prepare("SELECT name FROM sqlite_schema WHERE type = 'table'").pluck().all())
    .toEqual(expect.arrayContaining(["_migrations", "users", "projects"]));
  expect(applyMigrations(db, migrations)).toBe(0);
  expect(db.prepare("SELECT name FROM _migrations ORDER BY rowid").pluck().all())
    .toEqual(readdirSync(migrations).filter((file) => file.endsWith(".sql")).sort());
});

it("enforces non-null IDs and project ownership", () => {
  const db = freshDb();
  expect(() => db.prepare("INSERT INTO users (id, email, created_at) VALUES (NULL, ?, ?)")
    .run("test@example.com", new Date().toISOString()))
    .toThrow(expect.objectContaining({ code: "SQLITE_CONSTRAINT_NOTNULL" }));
  expect(() => projectsForSession({ userId: crypto.randomUUID() }).create("No user"))
    .toThrow(expect.objectContaining({ code: "SQLITE_CONSTRAINT_FOREIGNKEY" }));
});

it("scopes create, list and lookup to the verified user", () => {
  const db = freshDb();
  const accounts = ["alice", "bob"].map((name) => {
    const userId = crypto.randomUUID();
    db.prepare("INSERT INTO users (id, email, created_at) VALUES (?, ?, ?)")
      .run(userId, name + "@example.com", new Date().toISOString());
    return { userId, projects: projectsForSession({ userId }) };
  });
  const [alice, bob] = accounts;
  const row = alice.projects.create("Alice's project");
  expect(row.user_id).toBe(alice.userId);
  // SQLite implements ON DELETE RESTRICT with a trigger.
  expect(() => db.prepare("DELETE FROM users WHERE id = ?").run(alice.userId))
    .toThrow(expect.objectContaining({ code: "SQLITE_CONSTRAINT_TRIGGER" }));
  expect(alice.projects.get(row.id)).toEqual(row);
  expect(alice.projects.list()).toEqual([row]);
  expect(bob.projects.list()).toEqual([]);
  expect(bob.projects.get(row.id)).toBeUndefined();
  expect(() => projectsForSession({ userId: "" })).toThrow("Authentication required");
});

it.each([
  ["stray.sql", "SELECT 1", "Invalid migration name"],
  ["0001_duplicate.sql", "SELECT 1", "Duplicate migration number"],
  ["0002_bad.sql", "CREATE TABLE partial (id INTEGER); INVALID SQL", "syntax error"],
])("rejects %s without recording or partially applying it", (name, sql, message) => {
  const db = fixture.db = new Database(":memory:");
  const dir = mkdtempSync(join(tmpdir(), "migration-test-"));
  try {
    writeFileSync(join(dir, "0001_init.sql"), "SELECT 1");
    applyMigrations(db, dir);
    writeFileSync(join(dir, name), sql);
    expect(() => applyMigrations(db, dir)).toThrow(message);
    expect(db.prepare("SELECT 1 FROM sqlite_schema WHERE name = 'partial'").get()).toBeUndefined();
    expect(db.prepare("SELECT 1 FROM _migrations WHERE name = ?").get(name)).toBeUndefined();
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

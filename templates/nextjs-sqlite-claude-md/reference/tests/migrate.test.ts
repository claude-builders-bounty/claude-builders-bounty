import { describe, expect, it } from "vitest";
import Database from "better-sqlite3";
import { join } from "node:path";
import { applyMigrations } from "../scripts/migrate.mjs";

const MIGRATIONS = join(process.cwd(), "migrations");

function freshDb() {
  const db = new Database(":memory:");
  applyMigrations(db, MIGRATIONS);
  return db;
}

describe("migrations", () => {
  it("applies all migrations to an empty database", () => {
    const db = freshDb();
    const tables = db
      .prepare("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
      .all() as { name: string }[];
    expect(tables.map((t) => t.name)).toEqual([
      "_migrations",
      "projects",
      "users",
    ]);
    db.close();
  });

  it("is idempotent: re-running applies nothing", () => {
    const db = freshDb();
    expect(applyMigrations(db, MIGRATIONS)).toBe(0);
    db.close();
  });

  it("enforces foreign keys", () => {
    const db = freshDb();
    expect(() =>
      db
        .prepare(
          "INSERT INTO projects (id, name, owner_email, created_at) VALUES (?, ?, ?, ?)",
        )
        .run("p1", "Test", "missing@example.com", new Date().toISOString()),
    ).toThrow();
    db.close();
  });

  it("records each applied migration in _migrations", () => {
    const db = freshDb();
    const rows = db.prepare("SELECT name FROM _migrations").all() as {
      name: string;
    }[];
    expect(rows).toHaveLength(1);
    expect(rows[0].name).toBe("0001_init.sql");
    db.close();
  });
});

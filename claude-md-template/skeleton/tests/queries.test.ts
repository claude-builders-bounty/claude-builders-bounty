import assert from "node:assert/strict";
import { test } from "node:test";
import Database from "better-sqlite3";

import { runMigrations } from "../db/migrate.ts";
import { createUser, firstUser, listUsers } from "../db/queries/users.ts";

function freshDb(): Database.Database {
  const db = new Database(":memory:");
  db.pragma("foreign_keys = ON");
  runMigrations(db);
  return db;
}

test("createUser validates input and persists", () => {
  const db = freshDb();

  const user = createUser(db, { email: "ada@example.com", name: "Ada" });
  assert.equal(user.id, 1);
  assert.ok(user.created_at.length > 0);

  // Invalid email fails validation before touching the database.
  assert.throws(() => createUser(db, { email: "not-an-email", name: "x" }));
  // UNIQUE email: the second insert of the same address throws.
  assert.throws(() => createUser(db, { email: "ada@example.com", name: "Ada 2" }));
});

test("listUsers returns users in id order", () => {
  const db = freshDb();
  createUser(db, { email: "ada@example.com", name: "Ada" });
  createUser(db, { email: "grace@example.com", name: "Grace" });

  const users = listUsers(db);
  assert.equal(users.length, 2);
  assert.equal(users.at(0)?.email, "ada@example.com");

  const first = firstUser(db);
  assert.equal(first?.name, "Ada");
});
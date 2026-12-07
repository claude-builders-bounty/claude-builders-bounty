import type Database from "better-sqlite3";
import { z } from "zod";

import { getDb } from "../connection.ts";

// Row type lives next to the SQL that produces it. No codegen step, no drift.
export type User = {
  id: number;
  email: string;
  name: string;
  created_at: string;
};

const CreateUserInput = z.object({
  email: z.email(),
  name: z.string().min(1),
});

export type NewUser = z.input<typeof CreateUserInput>;

// Every query function takes an optional db handle (default: the shared
// connection), so tests inject a :memory: database and a future Turso swap
// stays local to db/connection.ts.

export function listUsers(db: Database.Database = getDb()): User[] {
  return db
    .prepare("SELECT id, email, name, created_at FROM users ORDER BY id")
    .all() as User[];
}

export function firstUser(db: Database.Database = getDb()): User | undefined {
  return db
    .prepare("SELECT id, email, name, created_at FROM users ORDER BY id LIMIT 1")
    .get() as User | undefined;
}

export function getUserByEmail(db: Database.Database = getDb(), email: string): User | undefined {
  return db
    .prepare("SELECT id, email, name, created_at FROM users WHERE email = ?")
    .get(email) as User | undefined;
}

export function createUser(db: Database.Database = getDb(), input: NewUser): User {
  const { email, name } = CreateUserInput.parse(input);
  // RETURNING: one atomic round trip instead of INSERT + SELECT.
  return db
    .prepare(
      "INSERT INTO users (email, name) VALUES (?, ?) RETURNING id, email, name, created_at",
    )
    .get(email, name) as User;
}
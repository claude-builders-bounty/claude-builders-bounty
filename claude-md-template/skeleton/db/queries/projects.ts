import type Database from "better-sqlite3";

import { getDb } from "../connection.ts";

export type Project = {
  id: number;
  user_id: number;
  name: string;
  created_at: string;
};

export function listProjects(db: Database.Database = getDb()): Project[] {
  return db
    .prepare("SELECT id, user_id, name, created_at FROM projects ORDER BY id")
    .all() as Project[];
}

export function createProject(
  db: Database.Database = getDb(),
  input: { userId: number; name: string },
): Project {
  return db
    .prepare(
      "INSERT INTO projects (user_id, name) VALUES (?, ?) RETURNING id, user_id, name, created_at",
    )
    .get(input.userId, input.name) as Project;
}
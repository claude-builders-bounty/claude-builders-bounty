import { db } from "../index";

/** Row shape mirrors the table schema (CLAUDE.md §6). */
export interface ProjectRow {
  id: string;
  name: string;
  owner_email: string;
  created_at: string;
}

export function listProjects(): ProjectRow[] {
  return db
    .prepare("SELECT id, name, owner_email, created_at FROM projects ORDER BY created_at DESC")
    .all() as ProjectRow[];
}

export function getProjectById(id: string): ProjectRow | undefined {
  return db
    .prepare("SELECT id, name, owner_email, created_at FROM projects WHERE id = ?")
    .get(id) as ProjectRow | undefined;
}

export function createProject(input: {
  id: string;
  name: string;
  ownerEmail: string;
  createdAt: string;
}): ProjectRow {
  db.prepare(
    "INSERT INTO projects (id, name, owner_email, created_at) VALUES (?, ?, ?, ?)",
  ).run(input.id, input.name, input.ownerEmail, input.createdAt);
  return getProjectById(input.id)!;
}

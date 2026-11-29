// All SQL for the notes feature. Every query is a prepared statement with
// `?` placeholders — values are never interpolated into SQL (CLAUDE.md §4.5).
import { getDb } from "@/lib/db";
import type { Note } from "./schema";

export function listNotes(limit: number, offset: number): Note[] {
  return getDb()
    .prepare(
      "SELECT id, title, body, created_at FROM notes ORDER BY id DESC LIMIT ? OFFSET ?",
    )
    .all(limit, offset) as Note[];
}

export function getNoteById(id: number): Note | undefined {
  return getDb()
    .prepare("SELECT id, title, body, created_at FROM notes WHERE id = ?")
    .get(id) as Note | undefined;
}

export function createNote(title: string, body: string): Note {
  const info = getDb()
    .prepare("INSERT INTO notes (title, body) VALUES (?, ?)")
    .run(title, body);
  const note = getNoteById(Number(info.lastInsertRowid));
  if (!note) throw new Error("inserted note not found");
  return note;
}

export function deleteNote(id: number): boolean {
  return getDb().prepare("DELETE FROM notes WHERE id = ?").run(id).changes > 0;
}

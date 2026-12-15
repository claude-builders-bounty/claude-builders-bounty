import { db } from "../index";

export interface ProjectRow {
  id: string;
  name: string;
  user_id: string;
  created_at: string;
}

// Server code must supply the verified session on each request. Never pass form data here.
export function projectsForSession({ userId }: { userId: string }) {
  if (!userId) throw new Error("Authentication required");

  return {
    list(): ProjectRow[] {
      return db.prepare<[string], ProjectRow>(
        `SELECT id, name, user_id, created_at FROM projects
         WHERE user_id = ? ORDER BY created_at DESC, id`,
      ).all(userId);
    },

    get(id: string): ProjectRow | undefined {
      return db.prepare<[string, string], ProjectRow>(
        `SELECT id, name, user_id, created_at FROM projects
         WHERE user_id = ? AND id = ?`,
      ).get(userId, id);
    },

    create(name: string): ProjectRow {
      const row = {
        id: crypto.randomUUID(),
        name,
        user_id: userId,
        created_at: new Date().toISOString(),
      };
      db.prepare<ProjectRow>(
        `INSERT INTO projects (id, name, user_id, created_at)
         VALUES (@id, @name, @user_id, @created_at)`,
      ).run(row);
      return row;
    },
  };
}

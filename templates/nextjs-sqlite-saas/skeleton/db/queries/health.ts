import { db } from '../client';

// Route handlers call this instead of writing SQL (CLAUDE.md R13).
export function pingDatabase(): boolean {
  const row = db.prepare('SELECT 1 AS ok').get() as { ok: number } | undefined;
  return row?.ok === 1;
}

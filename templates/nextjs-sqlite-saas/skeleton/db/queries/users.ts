import type { Statement } from 'better-sqlite3';
import { db } from '../client';
import { nowMs } from '../../lib/dates';
import { uuidv7 } from '../../lib/ids';

export type User = { id: number; publicId: string; email: string; displayName: string };

const statements = new Map<string, Statement>();

function prepared(sql: string): Statement {
  const cached = statements.get(sql);
  if (cached) return cached;
  const stmt = db.prepare(sql);
  statements.set(sql, stmt);
  return stmt;
}

export function upsertUser(email: string, displayName: string): User {
  const at = nowMs();
  // ON CONFLICT keeps the seeder idempotent (CLAUDE.md §8).
  prepared(
    'INSERT INTO users (public_id, email, display_name, created_at) VALUES (?, ?, ?, ?) ' +
      'ON CONFLICT(email) DO UPDATE SET display_name = excluded.display_name',
  ).run(uuidv7(), email, displayName, at);
  const row = prepared('SELECT id, public_id, email, display_name FROM users WHERE email = ?').get(email) as
    | { id: number; public_id: string; email: string; display_name: string }
    | undefined;
  if (!row) throw new Error('upsertUser lost the row: ' + email);
  return { id: row.id, publicId: row.public_id, email: row.email, displayName: row.display_name };
}

export function findUserByEmail(email: string): User | null {
  const row = prepared('SELECT id, public_id, email, display_name FROM users WHERE email = ?').get(email) as
    | { id: number; public_id: string; email: string; display_name: string }
    | undefined;
  return row ? { id: row.id, publicId: row.public_id, email: row.email, displayName: row.display_name } : null;
}

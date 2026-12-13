import type { Statement } from 'better-sqlite3';
import { db } from '../client';
import { nowMs } from '../../lib/dates';
import { uuidv7 } from '../../lib/ids';

export type ProjectStatus = 'active' | 'archived';

export type Project = {
  publicId: string;
  name: string;
  slug: string;
  status: ProjectStatus;
  dueAt: number | null;
  createdAt: number;
  updatedAt: number;
};

// R12: compiled once per process, never per request.
const statements = new Map<string, Statement>();

function prepared(sql: string): Statement {
  const cached = statements.get(sql);
  if (cached) return cached;
  const stmt = db.prepare(sql);
  statements.set(sql, stmt);
  return stmt;
}

const COLUMNS = 'public_id, name, slug, status, due_at, created_at, updated_at';

type Row = {
  public_id: string;
  name: string;
  slug: string;
  status: ProjectStatus;
  due_at: number | null;
  created_at: number;
  updated_at: number;
};

function toProject(row: Row): Project {
  return {
    publicId: row.public_id,
    name: row.name,
    slug: row.slug,
    status: row.status,
    dueAt: row.due_at,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

export function listProjectsForUser(userId: number, limit = 50): Project[] {
  // R15 (soft delete) + R16 (keyset-friendly LIMIT, never OFFSET).
  const rows = prepared(
    'SELECT ' + COLUMNS + ' FROM projects ' +
      'WHERE user_id = ? AND deleted_at IS NULL ' +
      'ORDER BY updated_at DESC, id DESC LIMIT ?',
  ).all(userId, limit) as Row[];
  return rows.map(toProject);
}

export function findProjectByPublicId(publicId: string): Project | null {
  const row = prepared(
    'SELECT ' + COLUMNS + ' FROM projects WHERE public_id = ? AND deleted_at IS NULL',
  ).get(publicId) as Row | undefined;
  return row ? toProject(row) : null;
}

export type CreateProjectInput = { userId: number; name: string; slug: string; dueAt?: number | null };

export function createProject(input: CreateProjectInput): Project {
  const at = nowMs();
  const publicId = uuidv7();
  prepared(
    'INSERT INTO projects (public_id, user_id, name, slug, due_at, created_at, updated_at) ' +
      'VALUES (@publicId, @userId, @name, @slug, @dueAt, @at, @at)',
  ).run({
    publicId,
    userId: input.userId,
    name: input.name,
    slug: input.slug,
    dueAt: input.dueAt ?? null,
    at,
  });
  const created = findProjectByPublicId(publicId);
  if (!created) throw new Error('Project vanished between INSERT and SELECT: ' + publicId);
  return created;
}

export function softDeleteProject(publicId: string): boolean {
  const result = prepared(
    'UPDATE projects SET deleted_at = ?, updated_at = ? WHERE public_id = ? AND deleted_at IS NULL',
  ).run(nowMs(), nowMs(), publicId);
  return result.changes === 1;
}

export function countLiveProjects(): number {
  const row = prepared('SELECT COUNT(*) AS n FROM projects WHERE deleted_at IS NULL').get() as { n: number };
  return row.n;
}

export type ProjectCount = { active: number; archived: number };

export function countProjectsByStatus(userId: number): ProjectCount {
  const rows = prepared(
    'SELECT status, COUNT(*) AS n FROM projects WHERE user_id = ? AND deleted_at IS NULL GROUP BY status',
  ).all(userId) as { status: ProjectStatus; n: number }[];
  const counts: ProjectCount = { active: 0, archived: 0 };
  for (const row of rows) counts[row.status] = row.n;
  return counts;
}

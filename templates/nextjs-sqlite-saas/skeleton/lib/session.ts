import { env } from './env';
import { findUserByEmail, upsertUser, type User } from '../db/queries/users';

const DEMO_EMAIL = 'demo@example.com';

/**
 * Stand-in for real auth. Everything downstream depends on this one seam:
 * swap the body for a cookie/session lookup and no page has to change
 * (CLAUDE.md C2 — reads take a user, they do not read ambient state).
 */
export async function getCurrentUser(): Promise<User> {
  const existing = findUserByEmail(DEMO_EMAIL);
  if (existing) return existing;
  if (env.NODE_ENV === 'production') {
    throw new Error('No signed-in user: replace lib/session.ts with real auth before deploying');
  }
  return upsertUser(DEMO_EMAIL, 'Demo User');
}

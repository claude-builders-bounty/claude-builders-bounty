-- 0002_sessions.sql — session storage.
-- A second migration to demonstrate the sequence: a new change is a new
-- file, never an edit of 0001. Token PKs are TEXT, not autoincrement.

CREATE TABLE sessions (
  id         TEXT PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_sessions_user_id ON sessions (user_id);
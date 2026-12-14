-- 0001_init.sql — base schema.
-- Additive by default (CLAUDE.md §5): never edit a merged migration.

CREATE TABLE users (
  id         TEXT PRIMARY KEY,          -- crypto.randomUUID() (§5)
  email      TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL              -- ISO-8601 UTC TEXT (§5)
);

CREATE TABLE projects (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  owner_email TEXT NOT NULL REFERENCES users(email) ON DELETE CASCADE,
  created_at  TEXT NOT NULL
);

CREATE INDEX idx_projects_owner_email ON projects (owner_email);

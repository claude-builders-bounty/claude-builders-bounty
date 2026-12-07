-- 0001_init.sql — core schema.
-- Conventions: tables plural snake_case, FKs <table>_id, indexes
-- idx_<table>_<column>, timestamps ISO-8601 UTC text.
-- Migrations are forward-only: never edit an applied file, add the next NNNN.

CREATE TABLE users (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  email      TEXT NOT NULL UNIQUE,
  name       TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE projects (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  name       TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_projects_user_id ON projects (user_id);
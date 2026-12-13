-- users + projects, the two tables every SaaS starts with.
CREATE TABLE users (
  id            INTEGER PRIMARY KEY,
  public_id     TEXT    NOT NULL UNIQUE,
  email         TEXT    NOT NULL UNIQUE,
  display_name  TEXT    NOT NULL,
  created_at    INTEGER NOT NULL DEFAULT (unixepoch('subsec') * 1000)
);

CREATE TABLE projects (
  id          INTEGER PRIMARY KEY,
  public_id   TEXT    NOT NULL UNIQUE,                     -- R10: the only id that leaves the process
  user_id     INTEGER NOT NULL REFERENCES users(id),        -- R5: enforced because foreign_keys = ON
  name        TEXT    NOT NULL,
  slug        TEXT    NOT NULL,
  status      TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
  archived    INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),  -- R9
  deleted_at  INTEGER,                                      -- R15: soft delete
  created_at  INTEGER NOT NULL DEFAULT (unixepoch('subsec') * 1000),  -- R7: epoch ms
  updated_at  INTEGER NOT NULL DEFAULT (unixepoch('subsec') * 1000),
  UNIQUE (user_id, slug)
);

CREATE INDEX idx_projects_user_id ON projects(user_id);                                    -- R11
CREATE INDEX idx_projects_live ON projects(user_id, updated_at DESC) WHERE deleted_at IS NULL;

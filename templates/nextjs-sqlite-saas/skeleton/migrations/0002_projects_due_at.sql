-- Additive change only: no rewrite, no data loss (CLAUDE.md R1/R3).
ALTER TABLE projects ADD COLUMN due_at INTEGER;

CREATE INDEX idx_projects_due_at ON projects(due_at) WHERE due_at IS NOT NULL;

-- 002_create_notes_title_index.sql — index for title search
CREATE INDEX IF NOT EXISTS idx_notes_title ON notes (title);

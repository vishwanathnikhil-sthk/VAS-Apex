"""Layout 11. Shipped with Apex 1.0.8, so it is never edited again. Work that belongs to no project: tasks, follow-ups, recurring tasks and templates."""

V11 = """
CREATE TABLE work_series (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'Task', party TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id),
  by_id INTEGER NOT NULL REFERENCES users(id), priority TEXT NOT NULL DEFAULT 'Medium', checklist TEXT NOT NULL DEFAULT '[]', every TEXT NOT NULL, day_no INTEGER NOT NULL DEFAULT 0,
  lead_days INTEGER NOT NULL DEFAULT 0, next_due TEXT NOT NULL, until TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE work (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'Task', party TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id),
  by_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, first_due TEXT NOT NULL, priority TEXT NOT NULL DEFAULT 'Medium', status TEXT NOT NULL, held TEXT NOT NULL DEFAULT '',
  checklist TEXT NOT NULL DEFAULT '[]', outcome TEXT NOT NULL DEFAULT '', ref TEXT NOT NULL DEFAULT '', ref_name TEXT NOT NULL DEFAULT '', series_id INTEGER REFERENCES work_series(id),
  ask_due TEXT NOT NULL DEFAULT '', ask_why TEXT NOT NULL DEFAULT '', moved INTEGER NOT NULL DEFAULT 0, returned INTEGER NOT NULL DEFAULT 0, returned_why TEXT NOT NULL DEFAULT '',
  started_at TEXT NOT NULL DEFAULT '', submitted_at TEXT NOT NULL DEFAULT '', done_at TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
  UNIQUE (series_id, first_due));
CREATE INDEX work_owner ON work(owner_id, status, due);
CREATE INDEX work_by ON work(by_id, status, due);
CREATE TABLE work_watch (work_id INTEGER NOT NULL REFERENCES work(id), user_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY (work_id, user_id));
CREATE TABLE work_templates (id INTEGER PRIMARY KEY, name TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', steps TEXT NOT NULL DEFAULT '[]', active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
"""

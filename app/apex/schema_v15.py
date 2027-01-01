"""Layout 15 (2.0.0): sales, purchase and billing documents are in the database too, and what the PCs need to exchange their changes.

docs         every document, setting and number counter that was a file of its own before. path: as the file was named
sync_rows    which change of a record counts: for each column that was changed on more than one PC, the time of the change
sync_gone    records that were removed, so an older change does not bring them back
set_aside    the version of a document that did not count when two PCs changed it at the same time
issues       what a person has to put right after two PCs did the same thing
The tables whose name begins with here_ stay on this PC.
"""
V15 = """
CREATE TABLE docs (path TEXT PRIMARY KEY, folder TEXT NOT NULL, data TEXT NOT NULL, mt INTEGER NOT NULL);
CREATE INDEX docs_folder ON docs(folder, mt);
CREATE TABLE sync_rows (tbl TEXT NOT NULL, pk TEXT NOT NULL, stamps TEXT NOT NULL, PRIMARY KEY (tbl, pk)) WITHOUT ROWID;
CREATE TABLE sync_gone (tbl TEXT NOT NULL, pk TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY (tbl, pk)) WITHOUT ROWID;
CREATE TABLE set_aside (key TEXT PRIMARY KEY, at TEXT NOT NULL, path TEXT NOT NULL, name TEXT NOT NULL, who TEXT NOT NULL, pc TEXT NOT NULL, kept TEXT NOT NULL, data TEXT NOT NULL, done_at TEXT NOT NULL DEFAULT '', done_by TEXT NOT NULL DEFAULT '');
CREATE TABLE issues (key TEXT PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL, tbl TEXT NOT NULL, pk TEXT NOT NULL, words TEXT NOT NULL, done_at TEXT NOT NULL DEFAULT '', done_by TEXT NOT NULL DEFAULT '');
CREATE TABLE here_changes (seq INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT NOT NULL, op TEXT NOT NULL, old TEXT, new TEXT);
CREATE TABLE here_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE here_files (path TEXT PRIMARY KEY, sha TEXT NOT NULL, size INTEGER NOT NULL, mt INTEGER NOT NULL);
CREATE TABLE here_out (n INTEGER PRIMARY KEY, data BLOB NOT NULL);
DROP INDEX entries_reversed_once;
CREATE INDEX entries_reverses ON entries(reverses) WHERE reverses IS NOT NULL;
CREATE TRIGGER entries_reversed_once BEFORE INSERT ON entries WHEN NEW.reverses IS NOT NULL AND EXISTS (SELECT 1 FROM entries WHERE reverses = NEW.reverses)
  BEGIN SELECT RAISE(ABORT, 'UNIQUE constraint failed: this entry is already reversed'); END;
"""

"""Layout 16 (2.0.0): the work before the order, purchase requests, stores, people at site, what ends a project, subcontractor recoveries, payment stages, and the file for Tally."""
V16 = """
CREATE TABLE opps (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, lead TEXT NOT NULL DEFAULT '', customer TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', gstin TEXT NOT NULL DEFAULT '',
  state_code TEXT NOT NULL DEFAULT '36', title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', requirement TEXT NOT NULL DEFAULT '', line TEXT NOT NULL, sector TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
  known INTEGER NOT NULL DEFAULT 0, value INTEGER NOT NULL DEFAULT 0, chance INTEGER NOT NULL DEFAULT 25, month TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id), consultant TEXT NOT NULL DEFAULT '', competitor TEXT NOT NULL DEFAULT '',
  next_on TEXT NOT NULL DEFAULT '', next_what TEXT NOT NULL DEFAULT '', stage TEXT NOT NULL DEFAULT 'Open', stage_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', quote TEXT NOT NULL DEFAULT '', ordered TEXT NOT NULL DEFAULT '',
  closed_at TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX opps_stage ON opps(stage, next_on);
CREATE TABLE opp_stages (id INTEGER PRIMARY KEY, opp_id INTEGER NOT NULL REFERENCES opps(id), stage TEXT NOT NULL, at TEXT NOT NULL, user_id INTEGER REFERENCES users(id));
CREATE INDEX opp_stages_opp ON opp_stages(opp_id);
CREATE TABLE calls (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref TEXT NOT NULL, on_day TEXT NOT NULL, how TEXT NOT NULL, note TEXT NOT NULL, promised TEXT NOT NULL DEFAULT '', next_on TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX calls_ref ON calls(kind, ref);
CREATE TABLE packages (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, line TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE designs (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, opp_id INTEGER NOT NULL REFERENCES opps(id), title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, status TEXT NOT NULL,
  paid INTEGER NOT NULL DEFAULT 0, by_id INTEGER NOT NULL REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX designs_opp ON designs(opp_id);
CREATE TABLE deliverables (
  id INTEGER PRIMARY KEY, design_id INTEGER NOT NULL REFERENCES designs(id), name TEXT NOT NULL, kind TEXT NOT NULL, package TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL, approved_by INTEGER REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX deliverables_design ON deliverables(design_id);
CREATE TABLE remarks (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, line_id INTEGER, source TEXT NOT NULL, who TEXT NOT NULL DEFAULT '', text TEXT NOT NULL, reply TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'Open',
  for_id INTEGER REFERENCES users(id), user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, closed_at TEXT NOT NULL DEFAULT '', closed_by INTEGER REFERENCES users(id));
CREATE INDEX remarks_ref ON remarks(kind, ref_id, status);
CREATE TABLE boqs (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, opp_id INTEGER NOT NULL REFERENCES opps(id), title TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', by_id INTEGER NOT NULL REFERENCES users(id),
  frozen_by INTEGER REFERENCES users(id), frozen_at TEXT NOT NULL DEFAULT '', quote TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, UNIQUE(number, version));
CREATE INDEX boqs_opp ON boqs(opp_id);
CREATE TABLE boq_lines (
  id INTEGER PRIMARY KEY, boq_id INTEGER NOT NULL REFERENCES boqs(id), pos INTEGER NOT NULL, uid TEXT NOT NULL, package TEXT NOT NULL DEFAULT '', line TEXT NOT NULL, section TEXT NOT NULL DEFAULT '', descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '',
  model TEXT NOT NULL DEFAULT '', alternatives TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, qty TEXT NOT NULL, gst_pct TEXT NOT NULL DEFAULT '18', budget TEXT NOT NULL DEFAULT '', budget_note TEXT NOT NULL DEFAULT '',
  added TEXT NOT NULL DEFAULT '0', margin TEXT NOT NULL DEFAULT '', rate TEXT NOT NULL DEFAULT '');
CREATE INDEX boq_lines_boq ON boq_lines(boq_id, pos);
CREATE TABLE rfqs (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, purpose TEXT NOT NULL, boq_id INTEGER REFERENCES boqs(id), project_id INTEGER REFERENCES projects(id), request_id INTEGER, title TEXT NOT NULL, reply_by TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, by_id INTEGER NOT NULL REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX rfqs_status ON rfqs(status, reply_by);
CREATE TABLE rfq_lines (
  id INTEGER PRIMARY KEY, rfq_id INTEGER NOT NULL REFERENCES rfqs(id), pos INTEGER NOT NULL, boq_line_id INTEGER REFERENCES boq_lines(id), order_line_id INTEGER, request_line_id INTEGER, line TEXT NOT NULL, descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '',
  hsn TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, qty TEXT NOT NULL, gst_pct TEXT NOT NULL DEFAULT '18');
CREATE INDEX rfq_lines_rfq ON rfq_lines(rfq_id, pos);
CREATE TABLE rfq_vendors (id INTEGER PRIMARY KEY, rfq_id INTEGER NOT NULL REFERENCES rfqs(id), vendor TEXT NOT NULL, master TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, sent_at TEXT NOT NULL DEFAULT '');
CREATE INDEX rfq_vendors_rfq ON rfq_vendors(rfq_id);
CREATE TABLE offers (
  id INTEGER PRIMARY KEY, rfq_vendor_id INTEGER NOT NULL REFERENCES rfq_vendors(id), round INTEGER NOT NULL, dated TEXT NOT NULL, valid_until TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', delivery TEXT NOT NULL DEFAULT '', warranty TEXT NOT NULL DEFAULT '',
  terms TEXT NOT NULL DEFAULT '', freight INTEGER NOT NULL DEFAULT 0, packing INTEGER NOT NULL DEFAULT 0, insurance INTEGER NOT NULL DEFAULT 0, customs INTEGER NOT NULL DEFAULT 0, spoke_to TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX offers_vendor ON offers(rfq_vendor_id, round);
CREATE TABLE offer_rates (id INTEGER PRIMARY KEY, offer_id INTEGER NOT NULL REFERENCES offers(id), rfq_line_id INTEGER NOT NULL REFERENCES rfq_lines(id), rate TEXT NOT NULL);
CREATE INDEX offer_rates_offer ON offer_rates(offer_id);
CREATE TABLE locks (
  id INTEGER PRIMARY KEY, rfq_line_id INTEGER NOT NULL REFERENCES rfq_lines(id), boq_uid TEXT NOT NULL DEFAULT '', boq_id INTEGER, offer_id INTEGER NOT NULL REFERENCES offers(id), vendor TEXT NOT NULL, master TEXT NOT NULL DEFAULT '', qty TEXT NOT NULL, rate TEXT NOT NULL,
  landed TEXT NOT NULL, first_rate TEXT NOT NULL, valid_until TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, undone_at TEXT NOT NULL DEFAULT '', undone_why TEXT NOT NULL DEFAULT '', po TEXT NOT NULL DEFAULT '');
CREATE INDEX locks_line ON locks(rfq_line_id);
CREATE INDEX locks_boq ON locks(boq_id, boq_uid);
CREATE TABLE margin_calls (
  id INTEGER PRIMARY KEY, boq_id INTEGER NOT NULL REFERENCES boqs(id), cost INTEGER NOT NULL, sell INTEGER NOT NULL, margin TEXT NOT NULL, mark TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, asked_by INTEGER NOT NULL REFERENCES users(id),
  asked_at TEXT NOT NULL, user_id INTEGER REFERENCES users(id), at TEXT NOT NULL DEFAULT '');
CREATE INDEX margin_calls_boq ON margin_calls(boq_id);
CREATE TABLE requests (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, purpose TEXT NOT NULL, project_id INTEGER REFERENCES projects(id), needed TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, outside INTEGER NOT NULL DEFAULT 0,
  reason TEXT NOT NULL DEFAULT '', by_id INTEGER NOT NULL REFERENCES users(id), decided_by INTEGER REFERENCES users(id), decided_at TEXT NOT NULL DEFAULT '', accepted_at TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX requests_status ON requests(status, needed);
CREATE TABLE request_lines (
  id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id), pos INTEGER NOT NULL, order_line_id INTEGER, line TEXT NOT NULL, descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, qty TEXT NOT NULL,
  cost TEXT NOT NULL DEFAULT '0', gst_pct TEXT NOT NULL DEFAULT '18');
CREATE INDEX request_lines_request ON request_lines(request_id, pos);
CREATE TABLE stores (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, kind TEXT NOT NULL, project_id INTEGER REFERENCES projects(id), state_code TEXT NOT NULL DEFAULT '36', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE lots (
  id INTEGER PRIMARY KEY, store_id INTEGER NOT NULL REFERENCES stores(id), item TEXT NOT NULL, descr TEXT NOT NULL, unit TEXT NOT NULL, line TEXT NOT NULL, order_line_id INTEGER, qty TEXT NOT NULL, cost TEXT NOT NULL, day TEXT NOT NULL,
  ref_kind TEXT NOT NULL DEFAULT '', ref TEXT NOT NULL DEFAULT '', ref_line TEXT NOT NULL DEFAULT '', from_lot INTEGER REFERENCES lots(id), user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX lots_store ON lots(store_id, item, day);
CREATE INDEX lots_ref ON lots(ref_kind, ref);
CREATE TABLE lot_uses (
  id INTEGER PRIMARY KEY, lot_id INTEGER NOT NULL REFERENCES lots(id), kind TEXT NOT NULL, qty TEXT NOT NULL, day TEXT NOT NULL, project_id INTEGER, po TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', ref_kind TEXT NOT NULL DEFAULT '', ref TEXT NOT NULL DEFAULT '',
  request_line_id INTEGER, user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX lot_uses_lot ON lot_uses(lot_id);
CREATE INDEX lot_uses_ref ON lot_uses(ref_kind, ref);
CREATE TABLE tests (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), order_line_id INTEGER NOT NULL REFERENCES order_lines(id), step TEXT NOT NULL, day TEXT NOT NULL, qty TEXT NOT NULL, report TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX tests_line ON tests(order_line_id, step);
CREATE TABLE line_steps (order_line_id INTEGER PRIMARY KEY REFERENCES order_lines(id), steps TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', package TEXT NOT NULL DEFAULT '');
CREATE TABLE workers (id INTEGER PRIMARY KEY, name TEXT NOT NULL, trade TEXT NOT NULL DEFAULT '', user_id INTEGER REFERENCES users(id), active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE day_rates (id INTEGER PRIMARY KEY, worker_id INTEGER NOT NULL REFERENCES workers(id), from_day TEXT NOT NULL, rate INTEGER NOT NULL);
CREATE INDEX day_rates_worker ON day_rates(worker_id, from_day);
CREATE TABLE attendance (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), day TEXT NOT NULL, worker_id INTEGER REFERENCES workers(id), vendor TEXT NOT NULL DEFAULT '', people INTEGER NOT NULL DEFAULT 1, part TEXT NOT NULL DEFAULT '1', note TEXT NOT NULL DEFAULT '',
  user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX attendance_day ON attendance(project_id, day);
CREATE INDEX attendance_worker ON attendance(worker_id, day);
CREATE TABLE site_sheets (key TEXT PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), day TEXT NOT NULL, made_by INTEGER NOT NULL REFERENCES users(id), made_at TEXT NOT NULL, in_by INTEGER REFERENCES users(id), in_at TEXT NOT NULL DEFAULT '');
CREATE TABLE papers (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), kind TEXT NOT NULL, data TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX papers_project ON papers(project_id, kind);
CREATE TABLE recoveries (
  id INTEGER PRIMARY KEY, vendor TEXT NOT NULL, project_id INTEGER NOT NULL REFERENCES projects(id), po TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL, day TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, bill TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, done_by INTEGER REFERENCES users(id), done_at TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX recoveries_vendor ON recoveries(vendor, status);
CREATE TABLE bill_steps (id INTEGER PRIMARY KEY, bill TEXT NOT NULL, step TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
CREATE INDEX bill_steps_bill ON bill_steps(bill);
CREATE TABLE cash_held (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, user_id INTEGER NOT NULL REFERENCES users(id), project_id INTEGER REFERENCES projects(id), kind TEXT NOT NULL, dated TEXT NOT NULL, amount INTEGER NOT NULL, account INTEGER, note TEXT NOT NULL DEFAULT '', money_id INTEGER,
  status TEXT NOT NULL, by_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX cash_held_user ON cash_held(user_id);
CREATE TABLE pay_stages (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), pos INTEGER NOT NULL, name TEXT NOT NULL, due_on TEXT NOT NULL, pct TEXT NOT NULL, lines TEXT NOT NULL DEFAULT '', days INTEGER NOT NULL DEFAULT 0, dated TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX pay_stages_project ON pay_stages(project_id, pos);
CREATE TABLE tally_files (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, since TEXT NOT NULL, upto TEXT NOT NULL, status TEXT NOT NULL, entries TEXT NOT NULL, sums TEXT NOT NULL, made_by INTEGER NOT NULL REFERENCES users(id), made_at TEXT NOT NULL, sent_at TEXT NOT NULL DEFAULT '',
  confirmed_at TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1);
CREATE TABLE vendor_checks (
  id INTEGER PRIMARY KEY, master TEXT NOT NULL, vendor TEXT NOT NULL, what TEXT NOT NULL, bank TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, by_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, decided_by INTEGER REFERENCES users(id),
  decided_at TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX vendor_checks_master ON vendor_checks(master, status);
CREATE TABLE passed (id INTEGER PRIMARY KEY, process INTEGER NOT NULL, what TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL);
CREATE INDEX passed_at ON passed(at);
CREATE TABLE actions (
  id INTEGER PRIMARY KEY, month TEXT NOT NULL, process INTEGER NOT NULL, what TEXT NOT NULL, cause TEXT NOT NULL DEFAULT '', action TEXT NOT NULL, owner_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, result TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, by_id INTEGER NOT NULL REFERENCES users(id), at TEXT NOT NULL, done_at TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX actions_status ON actions(status, due);
ALTER TABLE users ADD COLUMN post TEXT NOT NULL DEFAULT '';
ALTER TABLE po_lines ADD COLUMN order_line_id INTEGER;
CREATE INDEX po_lines_order ON po_lines(order_line_id);
UPDATE po_lines SET order_line_id = (SELECT order_line_id FROM needs WHERE needs.id = po_lines.need_id) WHERE need_id IS NOT NULL AND ext <> '';
ALTER TABLE pos ADD COLUMN purpose TEXT NOT NULL DEFAULT '';
INSERT INTO stores (id, name, kind) VALUES (1, 'Central Store', 'Central');
INSERT INTO packages (id, name, line) VALUES (1, 'False Ceiling', 'in'), (2, 'Partitions', 'in'), (3, 'Flooring', 'in'), (4, 'Furniture', 'in'), (5, 'Electrical', 'in'), (6, 'CCTV', 'it'), (7, 'Access Control', 'it'), (8, 'Fire Alarm', 'it'), (9, 'Networking', 'it'),
  (10, 'Audio Visual', 'it'), (11, 'Servers And Storage', 'it'), (12, 'Solar PV', 're'), (13, 'Design And Consulting', 'co');
"""

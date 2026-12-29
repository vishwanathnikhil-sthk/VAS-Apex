BEGIN TRANSACTION;
CREATE TABLE customers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, gstin TEXT NOT NULL DEFAULT '', state_code TEXT NOT NULL,
  address TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "customers" VALUES(1,'Deccan Office Parks','36AAMCV3708M1ZS','36','','','','',1,1,'2026-12-25T02:40:00');
CREATE TABLE enquiries (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT '', line TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '',
  owner_id INTEGER NOT NULL REFERENCES users(id), follow_up TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "enquiries" VALUES(1,'VA/E/26-27/001',1,'Reception refresh','','in',250000000,'',4,'2026-12-27','','Open','',1,'2026-12-25T02:40:00');
CREATE TABLE errors (id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, page TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE history (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, who TEXT NOT NULL, kind TEXT NOT NULL,
  ref_id INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
INSERT INTO "history" VALUES(1,'2026-12-25T02:40:00',NULL,'Apex','user',1,'Added','Owner Person, Owner');
INSERT INTO "history" VALUES(2,'2026-12-25T02:40:00',NULL,'Apex','user',2,'Added','Owner2 Person, Owner');
INSERT INTO "history" VALUES(3,'2026-12-25T02:40:00',NULL,'Apex','user',3,'Added','Admin Person, Admin');
INSERT INTO "history" VALUES(4,'2026-12-25T02:40:00',NULL,'Apex','user',4,'Added','Sales Person, Sales');
INSERT INTO "history" VALUES(5,'2026-12-25T02:40:00',NULL,'Apex','user',5,'Added','Sales2 Person, Sales');
INSERT INTO "history" VALUES(6,'2026-12-25T02:40:00',NULL,'Apex','user',6,'Added','Pm Person, Project Manager');
INSERT INTO "history" VALUES(7,'2026-12-25T02:40:00',NULL,'Apex','user',7,'Added','Site Person, Site Engineer');
INSERT INTO "history" VALUES(8,'2026-12-25T02:40:00',NULL,'Apex','user',8,'Added','Acc Person, Accountant');
INSERT INTO "history" VALUES(9,'2026-12-25T02:40:00',4,'Sales Person','customer',1,'Added','Deccan Office Parks');
INSERT INTO "history" VALUES(10,'2026-12-25T02:40:00',4,'Sales Person','enquiry',1,'Added','VA/E/26-27/001');
INSERT INTO "history" VALUES(11,'2026-12-25T02:40:00',4,'Sales Person','item',1,'Added','GYP, cost 1210.6');
INSERT INTO "history" VALUES(12,'2026-12-25T02:40:00',4,'Sales Person','quote',1,'Started','VA/Q/26-27/001');
INSERT INTO "history" VALUES(13,'2026-12-25T02:40:00',4,'Sales Person','quote',1,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(14,'2026-12-25T02:40:00',4,'Sales Person','quote',2,'Started','VA/Q/26-27/002');
INSERT INTO "history" VALUES(15,'2026-12-25T02:40:00',4,'Sales Person','quote',2,'Saved','1 items, total 1180.00');
INSERT INTO "history" VALUES(16,'2026-12-25T02:40:00',4,'Sales Person','quote',2,'Sent for approval','1 item below 15% margin: 1.01; Total margin is 10.0%, below 15%');
INSERT INTO "history" VALUES(17,'2026-12-25T02:40:00',4,'Sales Person','quote',3,'Started','VA/Q/26-27/003');
INSERT INTO "history" VALUES(18,'2026-12-25T02:40:00',4,'Sales Person','quote',3,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(19,'2026-12-25T02:40:00',4,'Sales Person','quote',3,'Approved within the limits','Margin 20.3%');
INSERT INTO "history" VALUES(20,'2026-12-25T02:40:00',4,'Sales Person','quote',4,'Started','VA/Q/26-27/004');
INSERT INTO "history" VALUES(21,'2026-12-25T02:40:00',4,'Sales Person','quote',4,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(22,'2026-12-25T02:40:00',4,'Sales Person','quote',4,'Approved within the limits','Margin 20.3%');
INSERT INTO "history" VALUES(23,'2026-12-25T02:40:00',4,'Sales Person','quote',4,'Sent to customer','Follow up 26-Dec-2026');
INSERT INTO "history" VALUES(24,'2026-12-25T02:40:00',4,'Sales Person','quote',5,'Started','VA/Q/26-27/005');
INSERT INTO "history" VALUES(25,'2026-12-25T02:40:00',4,'Sales Person','quote',5,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(26,'2026-12-25T02:40:00',4,'Sales Person','quote',5,'Approved within the limits','Margin 20.3%');
INSERT INTO "history" VALUES(27,'2026-12-25T02:40:00',4,'Sales Person','quote',5,'Sent to customer','Follow up 26-Dec-2026');
INSERT INTO "history" VALUES(28,'2026-12-25T02:40:00',4,'Sales Person','quote',5,'Won','Order SECRET-PO, project VA/P/26-27/001');
INSERT INTO "history" VALUES(29,'2026-12-25T02:40:00',4,'Sales Person','project',1,'Started','From VA/Q/26-27/005 version 1, order SECRET-PO');
INSERT INTO "history" VALUES(30,'2026-12-25T02:40:00',4,'Sales Person','quote',6,'Started','VA/Q/26-27/006');
INSERT INTO "history" VALUES(31,'2026-12-25T02:40:00',4,'Sales Person','quote',6,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(32,'2026-12-25T02:40:00',4,'Sales Person','quote',6,'Approved within the limits','Margin 20.3%');
INSERT INTO "history" VALUES(33,'2026-12-25T02:40:00',4,'Sales Person','quote',6,'Sent to customer','Follow up 26-Dec-2026');
INSERT INTO "history" VALUES(34,'2026-12-25T02:40:00',4,'Sales Person','quote',6,'Lost','Price');
INSERT INTO "history" VALUES(35,'2026-12-25T02:40:00',4,'Sales Person','quote',7,'Started','VA/Q/26-27/007');
INSERT INTO "history" VALUES(36,'2026-12-25T02:40:00',4,'Sales Person','quote',7,'Saved','3 items, total 113634.00');
INSERT INTO "history" VALUES(37,'2026-12-25T02:40:00',4,'Sales Person','quote',7,'Approved within the limits','Margin 20.3%');
INSERT INTO "history" VALUES(38,'2026-12-25T02:40:00',4,'Sales Person','quote',7,'Sent to customer','Follow up 26-Dec-2026');
INSERT INTO "history" VALUES(39,'2026-12-25T02:40:00',4,'Sales Person','quote',7,'Replaced by a new version','Change');
INSERT INTO "history" VALUES(40,'2026-12-25T02:40:00',4,'Sales Person','quote',8,'New version','VA/Q/26-27/007 version 2: Change');
CREATE TABLE items (
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, line TEXT NOT NULL, unit TEXT NOT NULL,
  make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '', gst_pct TEXT NOT NULL, parts TEXT NOT NULL DEFAULT '[]',
  wastage_pct TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL, margin_pct TEXT NOT NULL, priced_on TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "items" VALUES(1,'GYP','Gypsum partition','in','sq m','','','18','[]','0','1210.6','16.5','2026-12-25',1,1,'2026-12-25T02:40:00');
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "meta" VALUES('schema','1');
CREATE TABLE projects (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, quote_id INTEGER NOT NULL UNIQUE REFERENCES quotes(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '', po_number TEXT NOT NULL,
  po_date TEXT NOT NULL, handover TEXT NOT NULL, manager_id INTEGER NOT NULL REFERENCES users(id), value INTEGER NOT NULL,
  budget INTEGER NOT NULL, status TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "projects" VALUES(1,'VA/P/26-27/001',5,1,'Office work','Hyderabad','SECRET-PO','2026-12-25','2027-01-03',6,9630000,7677000,'Live',1,'2026-12-25T02:40:00');
CREATE TABLE quote_lines (
  id INTEGER PRIMARY KEY, quote_id INTEGER NOT NULL REFERENCES quotes(id), pos INTEGER NOT NULL, kind TEXT NOT NULL,
  line TEXT NOT NULL DEFAULT '', no TEXT NOT NULL DEFAULT '', descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL DEFAULT '', qty TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL DEFAULT '0', rate TEXT NOT NULL DEFAULT '0',
  gst_pct TEXT NOT NULL DEFAULT '0', parts TEXT NOT NULL DEFAULT '[]', wastage_pct TEXT NOT NULL DEFAULT '0',
  item_id INTEGER REFERENCES items(id), UNIQUE(quote_id, pos));
INSERT INTO "quote_lines" VALUES(1,1,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(2,1,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(3,1,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(4,1,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(5,1,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(6,2,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(7,2,1,'item','in','1.01','Gypsum partition','','','sq m','10','90','100','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(8,3,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(9,3,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(10,3,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(11,3,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(12,3,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(13,4,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(14,4,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(15,4,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(16,4,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(17,4,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(18,5,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(19,5,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(20,5,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(21,5,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(22,5,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(23,6,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(24,6,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(25,6,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(26,6,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(27,6,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(28,7,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(29,7,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(30,7,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(31,7,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(32,7,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(33,8,0,'section','in','1','Partitions','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(34,8,1,'item','in','1.01','Gypsum partition','','','sq m','10','100','150','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(35,8,2,'item','in','1.02','Mineral fibre ceiling','','','sq m','10','905','1200','18','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(36,8,3,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(37,8,4,'item','it','2.01','CAT6A data point','','','sq m','24','2780','3450','18','[]','0',NULL);
CREATE TABLE quotes (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, enquiry_id INTEGER REFERENCES enquiries(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), customer TEXT NOT NULL, title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '',
  dated TEXT NOT NULL, valid_until TEXT NOT NULL, terms TEXT NOT NULL DEFAULT '', disc_pct TEXT NOT NULL DEFAULT '0',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', needs TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id),
  submitted_by INTEGER REFERENCES users(id), approved_by INTEGER REFERENCES users(id), follow_up TEXT NOT NULL DEFAULT '',
  status_at TEXT NOT NULL, total_cost INTEGER NOT NULL DEFAULT 0, taxable INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0,
  grand INTEGER NOT NULL DEFAULT 0, returned INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
  UNIQUE(number, version));
INSERT INTO "quotes" VALUES(1,'VA/Q/26-27/001',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Draft','','',4,NULL,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,2,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(2,'VA/Q/26-27/002',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Waiting For Approval','','1 item below 15% margin: 1.01
Total margin is 10.0%, below 15%',4,4,NULL,'','2026-12-25T02:40:00',90000,100000,18000,118000,0,3,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(3,'VA/Q/26-27/003',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Approved','','',4,4,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,3,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(4,'VA/Q/26-27/004',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Sent','','',4,4,NULL,'2026-12-26','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,4,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(5,'VA/Q/26-27/005',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Won','','',4,4,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,5,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(6,'VA/Q/26-27/006',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Lost','Price','',4,4,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,5,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(7,'VA/Q/26-27/007',1,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Replaced','Change','',4,4,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,5,'2026-12-25T02:40:00');
INSERT INTO "quotes" VALUES(8,'VA/Q/26-27/007',2,NULL,1,'{"name": "Deccan Office Parks", "gstin": "36AAMCV3708M1ZS", "state_code": "36", "address": "", "contact": "", "phone": "", "email": ""}','Office work','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Draft','','',4,NULL,NULL,'','2026-12-25T02:40:00',7677000,9630000,1733400,11363400,0,1,'2026-12-25T02:40:00');
CREATE TABLE series (key TEXT PRIMARY KEY, next INTEGER NOT NULL);
INSERT INTO "series" VALUES('enquiry:26-27',2);
INSERT INTO "series" VALUES('quote:26-27',8);
INSERT INTO "series" VALUES('project:26-27',2);
CREATE TABLE sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), csrf TEXT NOT NULL,
  created_at TEXT NOT NULL, seen_at TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, role TEXT NOT NULL,
  pw_hash TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1,
  fails INTEGER NOT NULL DEFAULT 0, locked_until TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);
INSERT INTO "users" VALUES(1,'owner','Owner Person','Owner','scrypt:32768:8:1$EQXuIPyXYVqjIFkX$ad30ab5760bc5a9ef788fe0444211ac6d256c72466ccb7b7fe70ebd5541d8532787d5877c339ad1aa257f6ef6ede143c52c23564f3b9374253d6dcd35002fc82',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(2,'owner2','Owner2 Person','Owner','scrypt:32768:8:1$T53xGg0l87LuEDpu$8a214750d83b12ed074e0bb6d8e82de67d7ed243514daacdba8890efb702ec589ee5b3244b883440264f392bba6d941144b4e044e21c25813dbb83b79ef04f45',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(3,'admin','Admin Person','Admin','scrypt:32768:8:1$pO5jUVxIxse3xQpI$3a01014a71761ece873c3eb3b72eca06179926bc59d147507b96d15dfbdc114cc9bc5d2b0c5c832b25204fee4b36732935f8b7e65e27f614ef3b004cc2070cea',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(4,'sales','Sales Person','Sales','scrypt:32768:8:1$VPxKli4tSrSQR8oM$cd077c08f52986d8ad347d2fc8f96c0790d493bb16b1be5f3323a290580014866f7f9f121dd992d30b5cff10a0472064fd0a1a118de00f3b7a5a5f684120a14d',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(5,'sales2','Sales2 Person','Sales','scrypt:32768:8:1$8D6p6D5nx2NjMafM$4e9303986a61627455255d10f4ed30b14e10523771ab93df27b5e2149219ba6b32e61cea1a163459d9ca35ff2379f04959459c972f423102550679c9d4799e9a',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(6,'pm','Pm Person','Project Manager','scrypt:32768:8:1$yW73Jl2gwhqfZMCU$e1965a4272d38ebf46908da834e8d8318d1ccd961cdc6a2f94767dabd6ae7d85c946d24e45e823cd6aa0592e2888089c896671dc487c293df8e098ef45ce2a6f',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(7,'site','Site Person','Site Engineer','scrypt:32768:8:1$ygW820gkqnerIcee$1b79913b7e8cec80283c13eb62df395488647e48ccc5d9f9bf1f27574473328acaa2091b4b1b664ca0572a2b6871bc29972d4c4bde0e02094400e89596b80e46',0,1,0,'','','2026-12-25T02:40:00');
INSERT INTO "users" VALUES(8,'acc','Acc Person','Accountant','scrypt:32768:8:1$clJyPsEipCLDd0Kn$085ad7a00c07f1fe6b0c93b358f11c50004001919e049132aa375f78996cb0adbbfdd68315539a2204e89704ecce6e27d25736eb6a6b7cdb3789fa98c673e17c',0,1,0,'','','2026-12-25T02:40:00');
CREATE INDEX history_ref ON history(kind, ref_id, id);
CREATE UNIQUE INDEX customers_gstin ON customers(gstin) WHERE gstin <> '';
CREATE INDEX customers_name ON customers(name);
CREATE INDEX items_name ON items(name);
CREATE INDEX enquiries_status ON enquiries(status, follow_up);
CREATE INDEX quotes_status ON quotes(status, id);
CREATE INDEX quotes_customer ON quotes(customer_id);
CREATE INDEX quotes_enquiry ON quotes(enquiry_id);
CREATE TRIGGER history_no_update BEFORE UPDATE ON history BEGIN SELECT RAISE(ABORT, 'History cannot be changed'); END;
CREATE TRIGGER history_no_delete BEFORE DELETE ON history BEGIN SELECT RAISE(ABORT, 'History cannot be removed'); END;
CREATE TRIGGER lines_ins BEFORE INSERT ON quote_lines WHEN (SELECT status FROM quotes WHERE id = NEW.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER lines_upd BEFORE UPDATE ON quote_lines WHEN (SELECT status FROM quotes WHERE id = OLD.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER lines_del BEFORE DELETE ON quote_lines WHEN (SELECT status FROM quotes WHERE id = OLD.quote_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER quotes_no_delete BEFORE DELETE ON quotes BEGIN SELECT RAISE(ABORT, 'Quotations are never removed'); END;
CREATE TRIGGER quotes_money BEFORE UPDATE OF number, version, customer_id, customer, title, site, dated, valid_until, terms, disc_pct,
  total_cost, taxable, tax, grand ON quotes WHEN OLD.status <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
COMMIT;

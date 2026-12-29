BEGIN TRANSACTION;
CREATE TABLE accounts (
  code INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL, split TEXT NOT NULL, head TEXT NOT NULL, grp TEXT NOT NULL, side TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1);
INSERT INTO "accounts" VALUES(1001,'Equity Share Capital','Equity','company','Share Capital','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1051,'Securities Premium','Equity','company','Reserves and Surplus','Balance sheet','Cr','Use only if shares were issued above face value',1);
INSERT INTO "accounts" VALUES(1061,'Retained Earnings','Equity','company','Reserves and Surplus','Balance sheet','Cr','Past profits. This year’s profit is added in the balance sheet',1);
INSERT INTO "accounts" VALUES(1101,'Term Loans from Banks','Liability','company','Long-Term Borrowings','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1102,'Vehicle Loans','Liability','company','Long-Term Borrowings','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1111,'Loans from Directors','Liability','company','Long-Term Borrowings','Balance sheet','Cr','CA to confirm the director declaration and the long or short-term split',1);
INSERT INTO "accounts" VALUES(1121,'Retention Payable to Subcontractors, Over 1 Year','Liability','line','Other Long-Term Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1131,'Provision for Gratuity','Liability','company','Long-Term Provisions','Balance sheet','Cr','When it applies',1);
INSERT INTO "accounts" VALUES(1201,'Cash Credit and Overdraft','Liability','company','Short-Term Borrowings','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1202,'Loan Instalments Due Within 1 Year','Liability','company','Short-Term Borrowings','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1301,'Vendors: Micro and Small','Liability','line','Trade Payables: Micro and Small','Balance sheet','Cr','Udyam number on the vendor record decides this. The law wants it shown separately',1);
INSERT INTO "accounts" VALUES(1302,'Vendors: Others','Liability','line','Trade Payables: Others','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1303,'Subcontractors: Micro and Small','Liability','line','Trade Payables: Micro and Small','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1304,'Subcontractors: Others','Liability','line','Trade Payables: Others','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1305,'Goods Received, Not Yet Billed','Liability','line','Trade Payables: Others','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1401,'Advances from Customers','Liability','line','Other Current Liabilities','Balance sheet','Cr','Mobilisation advances, recovered through RA bills',1);
INSERT INTO "accounts" VALUES(1402,'Billed Ahead of Work Done','Liability','line','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1403,'Retention Payable to Subcontractors, Within 1 Year','Liability','line','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1411,'Output CGST','Liability','company','Other Current Liabilities','Balance sheet','Cr','One GST return for the company, so not split by line',1);
INSERT INTO "accounts" VALUES(1412,'Output SGST','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1413,'Output IGST','Liability','company','Other Current Liabilities','Balance sheet','Cr','Place of supply outside Telangana',1);
INSERT INTO "accounts" VALUES(1414,'Reverse Charge CGST Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','CA to list which purchases fall here',1);
INSERT INTO "accounts" VALUES(1415,'Reverse Charge SGST Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1416,'Reverse Charge IGST Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1421,'TDS Payable: Contractors','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1422,'TDS Payable: Professional Fees','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1423,'TDS Payable: Rent','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1424,'TDS Payable: Salaries','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1425,'TDS Payable: Others','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1431,'Provident Fund Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1432,'ESI Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1433,'Professional Tax Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1434,'Salaries and Wages Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1435,'Expense Claims Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1436,'Directors’ Remuneration Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1437,'Other Expenses Payable','Liability','company','Other Current Liabilities','Balance sheet','Cr','Rent, power and audit fee not yet billed',1);
INSERT INTO "accounts" VALUES(1501,'Provision for Defect Period and Warranty','Liability','line','Short-Term Provisions','Balance sheet','Cr','Set aside while the job runs, used after handover',1);
INSERT INTO "accounts" VALUES(1502,'Provision for Expected Contract Losses','Liability','line','Short-Term Provisions','Balance sheet','Cr','Book the full loss as soon as the forecast shows one',1);
INSERT INTO "accounts" VALUES(1503,'Provision for Bonus','Liability','company','Short-Term Provisions','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(1504,'Provision for Income Tax','Liability','company','Short-Term Provisions','Balance sheet','Cr','',1);
INSERT INTO "accounts" VALUES(2001,'Furniture and Fixtures','Asset','company','Property, Plant and Equipment','Balance sheet','Dr','Your own office only. Furniture for customers is 4004',1);
INSERT INTO "accounts" VALUES(2002,'Computers and Printers','Asset','company','Property, Plant and Equipment','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2003,'Office Equipment','Asset','company','Property, Plant and Equipment','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2004,'Tools and Test Equipment','Asset','company','Property, Plant and Equipment','Balance sheet','Dr','Cable testers, splicing machines, power tools',1);
INSERT INTO "accounts" VALUES(2005,'Vehicles','Asset','company','Property, Plant and Equipment','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2051,'Accumulated Depreciation','Asset','company','Property, Plant and Equipment','Balance sheet','Cr','Shown as a deduction',1);
INSERT INTO "accounts" VALUES(2061,'Software','Asset','company','Intangible Assets','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2062,'Accumulated Amortisation','Asset','company','Intangible Assets','Balance sheet','Cr','Shown as a deduction',1);
INSERT INTO "accounts" VALUES(2111,'Deferred Tax (Net)','Asset','company','Deferred Tax (Net)','Balance sheet','Dr','CA works this out',1);
INSERT INTO "accounts" VALUES(2121,'Rent and Utility Deposits','Asset','company','Long-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2131,'Retention Receivable, Over 1 Year','Asset','line','Other Non-Current Assets','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2132,'Fixed Deposits Over 1 Year','Asset','company','Other Non-Current Assets','Balance sheet','Dr','Includes margin held for bank guarantees',1);
INSERT INTO "accounts" VALUES(2201,'Materials in Store','Asset','line','Inventories','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2202,'Materials at Site, Not Yet Used','Asset','line','Inventories','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2203,'Goods in Transit','Asset','line','Inventories','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2301,'Customers','Asset','line','Trade Receivables','Balance sheet','Dr','One account. Each customer is a sub-ledger',1);
INSERT INTO "accounts" VALUES(2302,'Retention Receivable, Within 1 Year','Asset','line','Trade Receivables','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2303,'Provision for Doubtful Debts','Asset','line','Trade Receivables','Balance sheet','Cr','Shown as a deduction',1);
INSERT INTO "accounts" VALUES(2401,'Cash in Hand','Asset','company','Cash and Bank Balances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2402,'Bank: Main Current Account','Asset','company','Cash and Bank Balances','Balance sheet','Dr','Rename to your bank',1);
INSERT INTO "accounts" VALUES(2403,'Bank: Second Account','Asset','company','Cash and Bank Balances','Balance sheet','Dr','Rename, or switch off',1);
INSERT INTO "accounts" VALUES(2404,'Fixed Deposits Up to 1 Year','Asset','company','Cash and Bank Balances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2405,'Site Cash with Engineers','Asset','line','Short-Term Loans and Advances','Balance sheet','Dr','Each engineer is a sub-ledger',1);
INSERT INTO "accounts" VALUES(2501,'Advances to Vendors','Asset','line','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2502,'Advances to Subcontractors','Asset','line','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2503,'Advances to Employees','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2504,'EMD and Tender Deposits','Asset','line','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2505,'Prepaid Expenses','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2511,'Input CGST','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2512,'Input SGST','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2513,'Input IGST','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2514,'Input GST Not Yet in GSTR-2B','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','Held here until the vendor’s filing shows it',1);
INSERT INTO "accounts" VALUES(2515,'GST Cash Ledger','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2516,'GST TDS Receivable','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','Deducted by government customers',1);
INSERT INTO "accounts" VALUES(2517,'Income Tax TDS Receivable','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','Match with Form 26AS',1);
INSERT INTO "accounts" VALUES(2518,'Advance Tax Paid','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2519,'GST Paid on Customer Advances','Asset','company','Short-Term Loans and Advances','Balance sheet','Dr','Service advances only',1);
INSERT INTO "accounts" VALUES(2601,'Work Done, Not Yet Billed','Asset','line','Other Current Assets','Balance sheet','Dr','Also called unbilled revenue',1);
INSERT INTO "accounts" VALUES(2602,'Interest Accrued on Deposits','Asset','company','Other Current Assets','Balance sheet','Dr','',1);
INSERT INTO "accounts" VALUES(2901,'Suspense','Asset','company','Other Current Assets','Balance sheet','Dr','Must be zero before a month closes',1);
INSERT INTO "accounts" VALUES(3001,'Contract Revenue: Supply and Installation','Income','line','Revenue from Operations','Revenue','Cr','Turnkey fit-outs, ELV packages, solar plants',1);
INSERT INTO "accounts" VALUES(3002,'Sale of Goods Only','Income','line','Revenue from Operations','Revenue','Cr','No installation in the order',1);
INSERT INTO "accounts" VALUES(3003,'Installation and Commissioning Only','Income','line','Revenue from Operations','Revenue','Cr','Orders that price labour separately',1);
INSERT INTO "accounts" VALUES(3004,'Design and Consulting Fees','Income','line','Revenue from Operations','Revenue','Cr','Audits, design, tender support, PMC',1);
INSERT INTO "accounts" VALUES(3005,'AMC and Service Income','Income','line','Revenue from Operations','Revenue','Cr','Spread over the contract months',1);
INSERT INTO "accounts" VALUES(3006,'Change in Work Done, Not Yet Billed','Income','line','Revenue from Operations','Revenue','Cr','Brings revenue in line with progress. Partner of 2601 and 1402',1);
INSERT INTO "accounts" VALUES(3007,'Credit Notes and Rate Differences','Income','line','Revenue from Operations','Revenue','Dr','Reduces revenue',1);
INSERT INTO "accounts" VALUES(3101,'Scrap Sales','Income','line','Revenue from Operations','Revenue','Cr','Other operating revenue',1);
INSERT INTO "accounts" VALUES(3201,'Interest Income','Income','company','Other Income','Other income','Cr','',1);
INSERT INTO "accounts" VALUES(3202,'Discounts Received','Income','company','Other Income','Other income','Cr','',1);
INSERT INTO "accounts" VALUES(3203,'Profit on Sale of Assets','Income','company','Other Income','Other income','Cr','',1);
INSERT INTO "accounts" VALUES(3204,'Miscellaneous Income','Income','company','Other Income','Other income','Cr','',1);
INSERT INTO "accounts" VALUES(4001,'Equipment and Devices','Expense','line','Cost of Materials Consumed','Materials','Dr','Cameras, switches, AV, access, fire alarm, BMS',1);
INSERT INTO "accounts" VALUES(4002,'Cables, Conduits and Trays','Expense','line','Cost of Materials Consumed','Materials','Dr','',1);
INSERT INTO "accounts" VALUES(4003,'Boards, Ply, Laminates and Finishes','Expense','line','Cost of Materials Consumed','Materials','Dr','Gypsum, veneer, paint, flooring, glass',1);
INSERT INTO "accounts" VALUES(4004,'Furniture for Projects','Expense','line','Cost of Materials Consumed','Materials','Dr','Workstations, chairs, loose furniture',1);
INSERT INTO "accounts" VALUES(4005,'Solar Modules, Inverters and Structures','Expense','line','Cost of Materials Consumed','Materials','Dr','Include batteries',1);
INSERT INTO "accounts" VALUES(4006,'Hardware and Consumables','Expense','line','Cost of Materials Consumed','Materials','Dr','',1);
INSERT INTO "accounts" VALUES(4009,'Stock Adjustment','Expense','line','Cost of Materials Consumed','Materials','Dr','Partner of 2201 and 2202',1);
INSERT INTO "accounts" VALUES(4010,'Goods Bought for Supply-Only Orders','Expense','line','Purchases of Stock-in-Trade','Materials','Dr','Partner of 3002',1);
INSERT INTO "accounts" VALUES(4101,'Subcontract: Labour Only','Expense','line','Other Expenses','Subcontract','Dr','Carpentry, painting, cabling gangs',1);
INSERT INTO "accounts" VALUES(4102,'Subcontract: Labour with Material','Expense','line','Other Expenses','Subcontract','Dr','',1);
INSERT INTO "accounts" VALUES(4103,'Subcontract: Installation and Testing','Expense','line','Other Expenses','Subcontract','Dr','',1);
INSERT INTO "accounts" VALUES(4104,'Design Consultants for Projects','Expense','line','Other Expenses','Subcontract','Dr','',1);
INSERT INTO "accounts" VALUES(4111,'Site Wages: Own Staff','Expense','line','Employee Benefits Expense','Site costs','Dr','Site engineers, supervisors, technicians',1);
INSERT INTO "accounts" VALUES(4112,'Contract Labour','Expense','line','Other Expenses','Site costs','Dr','',1);
INSERT INTO "accounts" VALUES(4121,'Freight and Transport','Expense','line','Other Expenses','Site costs','Dr','',1);
INSERT INTO "accounts" VALUES(4122,'Tools and Equipment Hire','Expense','line','Other Expenses','Site costs','Dr','Scaffolding, lifts, cutting machines',1);
INSERT INTO "accounts" VALUES(4123,'Site Travel, Stay and Food','Expense','line','Other Expenses','Site costs','Dr','',1);
INSERT INTO "accounts" VALUES(4124,'Site Office, Power and Water','Expense','line','Other Expenses','Site costs','Dr','',1);
INSERT INTO "accounts" VALUES(4125,'Approvals and Inspection Fees','Expense','line','Other Expenses','Site costs','Dr','Net metering, electrical inspectorate, fire',1);
INSERT INTO "accounts" VALUES(4126,'Site Insurance','Expense','line','Other Expenses','Site costs','Dr','',1);
INSERT INTO "accounts" VALUES(4127,'Building Workers’ Cess','Expense','line','Other Expenses','Site costs','Dr','Where the customer deducts it',1);
INSERT INTO "accounts" VALUES(4128,'Defect Period and Warranty Cost','Expense','line','Other Expenses','Site costs','Dr','Partner of 1501',1);
INSERT INTO "accounts" VALUES(4129,'Expected Contract Losses','Expense','line','Other Expenses','Site costs','Dr','Partner of 1502',1);
INSERT INTO "accounts" VALUES(4130,'Liquidated Damages and Deductions','Expense','line','Other Expenses','Site costs','Dr','Delay penalties by customers',1);
INSERT INTO "accounts" VALUES(5001,'Salaries','Expense','either','Employee Benefits Expense','Shared costs','Dr','Staff who serve one line go to that line. The rest go to Company',1);
INSERT INTO "accounts" VALUES(5002,'Directors’ Remuneration','Expense','company','Employee Benefits Expense','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5003,'Employer PF and ESI','Expense','either','Employee Benefits Expense','Shared costs','Dr','Follows the salary',1);
INSERT INTO "accounts" VALUES(5004,'Staff Welfare and Training','Expense','either','Employee Benefits Expense','Shared costs','Dr','OEM certifications go to their line',1);
INSERT INTO "accounts" VALUES(5005,'Bonus and Gratuity','Expense','company','Employee Benefits Expense','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5101,'Office Rent','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5102,'Electricity and Water','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5103,'Office Upkeep','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5104,'Phone and Internet','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5105,'Software Subscriptions','Expense','either','Other Expenses','Shared costs','Dr','Design tools can go to one line',1);
INSERT INTO "accounts" VALUES(5106,'Printing, Stationery and Courier','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5107,'Office Travel','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5108,'Vehicle Running','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5109,'Marketing and Website','Expense','either','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5110,'Tender Fees and Samples','Expense','line','Other Expenses','Line overheads','Dr','Cost of bids, won or lost',1);
INSERT INTO "accounts" VALUES(5111,'Legal and Professional Fees','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5112,'Audit Fee','Expense','company','Other Expenses','Shared costs','Dr','The law wants it shown separately in the notes',1);
INSERT INTO "accounts" VALUES(5113,'Company Law Filing Fees','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5114,'Insurance: Office and Staff','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5115,'Repairs and Maintenance','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5116,'Rates and Taxes','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5117,'Bad Debts Written Off','Expense','line','Other Expenses','Line overheads','Dr','',1);
INSERT INTO "accounts" VALUES(5118,'GST Credit Not Allowed','Expense','either','Other Expenses','Shared costs','Dr','CA to list blocked credits',1);
INSERT INTO "accounts" VALUES(5119,'Interest and Late Fees on Taxes','Expense','company','Other Expenses','Shared costs','Dr','Kept apart because income tax may disallow it',1);
INSERT INTO "accounts" VALUES(5120,'Round-Off','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(5121,'Company Formation Expenses','Expense','company','Other Expenses','Shared costs','Dr','First year only',1);
INSERT INTO "accounts" VALUES(5122,'Miscellaneous Expenses','Expense','company','Other Expenses','Shared costs','Dr','Keep it small',1);
INSERT INTO "accounts" VALUES(6001,'Interest on Loans','Expense','company','Finance Costs','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(6002,'Bank Charges','Expense','company','Other Expenses','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(6003,'Bank Guarantee Commission','Expense','line','Finance Costs','Line overheads','Dr','Follows the project it was given for',1);
INSERT INTO "accounts" VALUES(6101,'Depreciation','Expense','company','Depreciation and Amortisation','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(6102,'Amortisation','Expense','company','Depreciation and Amortisation','Shared costs','Dr','',1);
INSERT INTO "accounts" VALUES(6201,'Income Tax: Current Year','Expense','company','Current Tax','Tax','Dr','',1);
INSERT INTO "accounts" VALUES(6202,'Deferred Tax','Expense','company','Deferred Tax','Tax','Dr','',1);
INSERT INTO "accounts" VALUES(6203,'Income Tax: Earlier Years','Expense','company','Current Tax','Tax','Dr','',1);
CREATE TABLE bank_lines (
  id INTEGER PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(code), day TEXT NOT NULL, text TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '', amount INTEGER NOT NULL, same INTEGER NOT NULL,
  entry_line_id INTEGER REFERENCES entry_lines(id), matched_by TEXT NOT NULL DEFAULT '', UNIQUE(account, day, text, ref, amount, same));
INSERT INTO "bank_lines" VALUES(1,2402,'2026-12-05','NEFT CR UTR00451 TRIAL FOODS','UTR00451',40000000,1,3,'Apex');
INSERT INTO "bank_lines" VALUES(2,2402,'2026-12-24','NEFT DR UTR00503 RENT','UTR00503',-3500000,1,12,'Apex');
INSERT INTO "bank_lines" VALUES(3,2402,'2026-12-24','SMS CHARGES','',-1770,1,NULL,'');
CREATE TABLE changes (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, project_id INTEGER NOT NULL REFERENCES projects(id), title TEXT NOT NULL, reason TEXT NOT NULL,
  days INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, lines TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, cost INTEGER NOT NULL DEFAULT 0,
  customer_ref TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id), submitted_by INTEGER REFERENCES users(id),
  approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "changes" VALUES(1,'VA/X/26-27/001',1,'Walkway between panel rows','Asked by the plant manager on site',4,'Draft','[{"line": "re", "descr": "GI walkway, 450 mm wide", "hsn": "", "unit": "metre", "qty": "60", "cost": "1450", "rate": "1950", "gst_pct": "18"}]',11700000,8700000,'',4,NULL,NULL,'2026-12-25T12:46:32',1,'2026-12-25T12:46:32');
CREATE TABLE customers (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, gstin TEXT NOT NULL DEFAULT '', state_code TEXT NOT NULL,
  address TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, city TEXT NOT NULL DEFAULT '', pin TEXT NOT NULL DEFAULT '');
INSERT INTO "customers" VALUES(1,'Example Hospitals','','36','Plot 1, Example Road','Facilities head','','',1,1,'2026-12-25T12:46:32','Hyderabad','500001');
INSERT INTO "customers" VALUES(2,'Sample Software Park','','36','Plot 1, Example Road','Projects','','',1,1,'2026-12-25T12:46:32','Hyderabad','500001');
INSERT INTO "customers" VALUES(3,'Model College of Engineering','','37','Plot 1, Example Road','Registrar','','',1,1,'2026-12-25T12:46:32','Bengaluru','560001');
INSERT INTO "customers" VALUES(4,'Trial Foods','','29','Plot 1, Example Road','Plant manager','','',1,1,'2026-12-25T12:46:32','Bengaluru','560001');
INSERT INTO "customers" VALUES(5,'Specimen Bank','','36','Plot 1, Example Road','Premises','','',1,1,'2026-12-25T12:46:32','Hyderabad','500001');
CREATE TABLE enquiries (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL,
  site TEXT NOT NULL DEFAULT '', line TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '',
  owner_id INTEGER NOT NULL REFERENCES users(id), follow_up TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "enquiries" VALUES(1,'VA/E/26-27/001',1,'Third floor fit-out','','in',420000000,'',3,'2026-12-25','','Quoted','',2,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(2,'VA/E/26-27/002',2,'Reception and meeting rooms','','in',180000000,'',3,'2026-12-23','','Quoted','',2,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(3,'VA/E/26-27/003',3,'Campus network, block B','','it',360000000,'',3,'2026-12-28','','Quoted','',2,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(4,'VA/E/26-27/004',4,'Rooftop solar, 60 kWp','','re',290000000,'',3,'2026-12-26','','Won','Order PO/103',3,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(5,'VA/E/26-27/005',5,'Branch refresh, two sites','','in',220000000,'',3,'2026-12-30','','Open','',1,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(6,'VA/E/26-27/006',1,'Nurse call and CCTV','','it',260000000,'',3,'2026-12-24','','Won','Order PO/105',3,'2026-12-25T12:46:32');
INSERT INTO "enquiries" VALUES(7,'VA/E/26-27/007',3,'Lab design review','','co',35000000,'',3,'2026-12-31','','Open','',1,'2026-12-25T12:46:32');
CREATE TABLE entries (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, dated TEXT NOT NULL, kind TEXT NOT NULL, ref_id INTEGER, note TEXT NOT NULL, reverses INTEGER REFERENCES entries(id),
  user_id INTEGER REFERENCES users(id), who TEXT NOT NULL, at TEXT NOT NULL, seal TEXT NOT NULL);
INSERT INTO "entries" VALUES(1,'VA/JV/26-27/00001','2026-12-20','vbill',1,'Bill ES/204, Example Solar Traders',NULL,6,'Practice Accounts','2026-12-25T12:46:32','b5928cb7561ddb6a1eb3bfe787d7f740a73182198141b20d1e9661a445e03eec');
INSERT INTO "entries" VALUES(2,'VA/JV/26-27/00002','2026-12-05','money',1,'Receipt VA/RC/26-27/001',NULL,6,'Practice Accounts','2026-12-25T12:46:32','c9dc59952912f49252785989ca8c1bb6aa7c19dfdbb113600b08ef2ffeccb59e');
INSERT INTO "entries" VALUES(3,'VA/JV/26-27/00003','2026-12-23','invoice',1,'Invoice VA/26-27/0001, Rooftop solar, 60 kWp',NULL,6,'Practice Accounts','2026-12-25T12:46:32','12fb421ac7faa8675537d56fd3245e42c28a7234a74838fa8a7671df9ce69b8a');
INSERT INTO "entries" VALUES(4,'VA/JV/26-27/00004','2026-12-24','money',3,'Payment VA/PY/26-27/002, Office rent',NULL,6,'Practice Accounts','2026-12-25T12:46:32','33c0d858d8805524825792251e62ac6b68b2aa0aae71a858f63cb51c89bb4e0e');
CREATE TABLE entry_lines (
  id INTEGER PRIMARY KEY, entry_id INTEGER NOT NULL REFERENCES entries(id), account INTEGER NOT NULL REFERENCES accounts(code), line TEXT NOT NULL, project_id INTEGER REFERENCES projects(id),
  party_kind TEXT NOT NULL DEFAULT '', party_id INTEGER, doc_kind TEXT NOT NULL DEFAULT '', doc_id INTEGER, amount INTEGER NOT NULL CHECK (amount <> 0));
INSERT INTO "entry_lines" VALUES(1,1,4005,'re',1,'',NULL,'',NULL,55576800);
INSERT INTO "entry_lines" VALUES(2,1,1301,'re',1,'vendor',1,'vbill',1,-55576800);
INSERT INTO "entry_lines" VALUES(3,2,2402,'hq',NULL,'',NULL,'',NULL,40000000);
INSERT INTO "entry_lines" VALUES(4,2,1401,'re',1,'customer',4,'advance',1,-40000000);
INSERT INTO "entry_lines" VALUES(5,3,3001,'re',1,'',NULL,'',NULL,-53439237);
INSERT INTO "entry_lines" VALUES(6,3,1411,'hq',NULL,'',NULL,'',NULL,-4809531);
INSERT INTO "entry_lines" VALUES(7,3,1412,'hq',NULL,'',NULL,'',NULL,-4809531);
INSERT INTO "entry_lines" VALUES(8,3,5120,'hq',NULL,'',NULL,'',NULL,-1);
INSERT INTO "entry_lines" VALUES(9,3,2301,'re',1,'customer',4,'invoice',1,50386339);
INSERT INTO "entry_lines" VALUES(10,3,2302,'re',1,'customer',4,'retention',1,2671961);
INSERT INTO "entry_lines" VALUES(11,3,1401,'re',1,'customer',4,'advance',1,10000000);
INSERT INTO "entry_lines" VALUES(12,4,2402,'hq',NULL,'',NULL,'',NULL,-3500000);
INSERT INTO "entry_lines" VALUES(13,4,5101,'hq',NULL,'',NULL,'',NULL,3500000);
CREATE TABLE errors (id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, page TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE files (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL, size INTEGER NOT NULL, sha TEXT NOT NULL,
  at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id));
INSERT INTO "files" VALUES(1,'site_day',1,'roof.jpg','image/jpeg',20729,'b1a898a738f7bb1b5196af01d3ad7a85404e20e5105e34257490d0fe5047c151','2026-12-25T12:46:32',5);
CREATE TABLE grn_lines (
  id INTEGER PRIMARY KEY, grn_id INTEGER NOT NULL REFERENCES grns(id), po_line_id INTEGER NOT NULL REFERENCES po_lines(id), qty TEXT NOT NULL, rejected TEXT NOT NULL DEFAULT '0');
INSERT INTO "grn_lines" VALUES(1,1,1,'45','0');
CREATE TABLE grns (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, po_id INTEGER NOT NULL REFERENCES pos(id), day TEXT NOT NULL, challan TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
INSERT INTO "grns" VALUES(1,'VA/GR/26-27/001',1,'2026-12-19','DC-118','',5,'2026-12-25T12:46:32');
CREATE TABLE history (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, user_id INTEGER, who TEXT NOT NULL, kind TEXT NOT NULL,
  ref_id INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
INSERT INTO "history" VALUES(1,'2026-12-25T12:46:31',NULL,'Apex','user',1,'Added','Practice Owner, Owner');
INSERT INTO "history" VALUES(2,'2026-12-25T12:46:31',NULL,'Apex','user',2,'Added','Practice Admin, Admin');
INSERT INTO "history" VALUES(3,'2026-12-25T12:46:31',NULL,'Apex','user',3,'Added','Practice Sales, Sales');
INSERT INTO "history" VALUES(4,'2026-12-25T12:46:32',NULL,'Apex','user',4,'Added','Practice Manager, Project Manager');
INSERT INTO "history" VALUES(5,'2026-12-25T12:46:32',NULL,'Apex','user',5,'Added','Practice Site, Site Engineer');
INSERT INTO "history" VALUES(6,'2026-12-25T12:46:32',NULL,'Apex','user',6,'Added','Practice Accounts, Accountant');
INSERT INTO "history" VALUES(7,'2026-12-25T12:46:32',3,'Practice Sales','item',1,'Added','INT-GYP-01, cost 1108.00');
INSERT INTO "history" VALUES(8,'2026-12-25T12:46:32',3,'Practice Sales','item',2,'Added','INT-CEI-01, cost 936.20');
INSERT INTO "history" VALUES(9,'2026-12-25T12:46:32',3,'Practice Sales','item',3,'Added','INT-WS-01, cost 12782.00');
INSERT INTO "history" VALUES(10,'2026-12-25T12:46:32',3,'Practice Sales','item',4,'Added','ELV-CAT6A, cost 2777.50');
INSERT INTO "history" VALUES(11,'2026-12-25T12:46:32',3,'Practice Sales','item',5,'Added','ELV-CAM-01, cost 6850.00');
INSERT INTO "history" VALUES(12,'2026-12-25T12:46:32',3,'Practice Sales','item',6,'Added','REN-SOL-01, cost 15438.00');
INSERT INTO "history" VALUES(13,'2026-12-25T12:46:32',3,'Practice Sales','item',7,'Added','CON-DES-01, cost 7000.00');
INSERT INTO "history" VALUES(14,'2026-12-25T12:46:32',3,'Practice Sales','customer',1,'Added','Example Hospitals');
INSERT INTO "history" VALUES(15,'2026-12-25T12:46:32',3,'Practice Sales','customer',2,'Added','Sample Software Park');
INSERT INTO "history" VALUES(16,'2026-12-25T12:46:32',3,'Practice Sales','customer',3,'Added','Model College of Engineering');
INSERT INTO "history" VALUES(17,'2026-12-25T12:46:32',3,'Practice Sales','customer',4,'Added','Trial Foods');
INSERT INTO "history" VALUES(18,'2026-12-25T12:46:32',3,'Practice Sales','customer',5,'Added','Specimen Bank');
INSERT INTO "history" VALUES(19,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',1,'Added','VA/E/26-27/001');
INSERT INTO "history" VALUES(20,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',2,'Added','VA/E/26-27/002');
INSERT INTO "history" VALUES(21,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',3,'Added','VA/E/26-27/003');
INSERT INTO "history" VALUES(22,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',4,'Added','VA/E/26-27/004');
INSERT INTO "history" VALUES(23,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',5,'Added','VA/E/26-27/005');
INSERT INTO "history" VALUES(24,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',6,'Added','VA/E/26-27/006');
INSERT INTO "history" VALUES(25,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',7,'Added','VA/E/26-27/007');
INSERT INTO "history" VALUES(26,'2026-12-25T12:46:32',3,'Practice Sales','quote',1,'Started','VA/Q/26-27/001');
INSERT INTO "history" VALUES(27,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',1,'Quoted','');
INSERT INTO "history" VALUES(28,'2026-12-25T12:46:32',3,'Practice Sales','quote',1,'Saved','5 items, total 2954652.00');
INSERT INTO "history" VALUES(29,'2026-12-25T12:46:32',3,'Practice Sales','quote',2,'Started','VA/Q/26-27/002');
INSERT INTO "history" VALUES(30,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',2,'Quoted','');
INSERT INTO "history" VALUES(31,'2026-12-25T12:46:32',3,'Practice Sales','quote',2,'Saved','3 items, total 816416.00');
INSERT INTO "history" VALUES(32,'2026-12-25T12:46:32',3,'Practice Sales','quote',2,'Sent for approval','1 item below 15% margin: 1.01');
INSERT INTO "history" VALUES(33,'2026-12-25T12:46:32',3,'Practice Sales','quote',3,'Started','VA/Q/26-27/003');
INSERT INTO "history" VALUES(34,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',3,'Quoted','');
INSERT INTO "history" VALUES(35,'2026-12-25T12:46:32',3,'Practice Sales','quote',3,'Saved','2 items, total 1845415.00');
INSERT INTO "history" VALUES(36,'2026-12-25T12:46:32',3,'Practice Sales','quote',3,'Approved within the limits','Margin 22.0%');
INSERT INTO "history" VALUES(37,'2026-12-25T12:46:32',3,'Practice Sales','quote',3,'Sent to customer','Follow up 25-Dec-2026');
INSERT INTO "history" VALUES(38,'2026-12-25T12:46:32',3,'Practice Sales','quote',4,'Started','VA/Q/26-27/004');
INSERT INTO "history" VALUES(39,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',4,'Quoted','');
INSERT INTO "history" VALUES(40,'2026-12-25T12:46:32',3,'Practice Sales','quote',4,'Saved','1 items, total 2569042.00');
INSERT INTO "history" VALUES(41,'2026-12-25T12:46:32',3,'Practice Sales','quote',4,'Approved within the limits','Margin 22.0%');
INSERT INTO "history" VALUES(42,'2026-12-25T12:46:32',3,'Practice Sales','quote',4,'Sent to customer','Follow up 28-Dec-2026');
INSERT INTO "history" VALUES(43,'2026-12-25T12:46:32',3,'Practice Sales','quote',4,'Won','Order PO/103, project VA/P/26-27/001');
INSERT INTO "history" VALUES(44,'2026-12-25T12:46:32',3,'Practice Sales','project',1,'Started','From VA/Q/26-27/004 version 1, order PO/103');
INSERT INTO "history" VALUES(45,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',4,'Won','Order PO/103');
INSERT INTO "history" VALUES(46,'2026-12-25T12:46:32',3,'Practice Sales','project',1,'Plan made','9 tasks');
INSERT INTO "history" VALUES(47,'2026-12-25T12:46:32',3,'Practice Sales','quote',5,'Started','VA/Q/26-27/005');
INSERT INTO "history" VALUES(48,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',6,'Quoted','');
INSERT INTO "history" VALUES(49,'2026-12-25T12:46:32',3,'Practice Sales','quote',5,'Saved','1 items, total 1554423.00');
INSERT INTO "history" VALUES(50,'2026-12-25T12:46:32',3,'Practice Sales','quote',5,'Approved within the limits','Margin 22.0%');
INSERT INTO "history" VALUES(51,'2026-12-25T12:46:32',3,'Practice Sales','quote',5,'Sent to customer','Follow up 28-Dec-2026');
INSERT INTO "history" VALUES(52,'2026-12-25T12:46:32',3,'Practice Sales','quote',5,'Won','Order PO/105, project VA/P/26-27/002');
INSERT INTO "history" VALUES(53,'2026-12-25T12:46:32',3,'Practice Sales','project',2,'Started','From VA/Q/26-27/005 version 1, order PO/105');
INSERT INTO "history" VALUES(54,'2026-12-25T12:46:32',3,'Practice Sales','enquiry',6,'Won','Order PO/105');
INSERT INTO "history" VALUES(55,'2026-12-25T12:46:32',3,'Practice Sales','project',2,'Plan made','9 tasks');
INSERT INTO "history" VALUES(56,'2026-12-25T12:46:32',1,'Practice Owner','settings',0,'Changed company','signatory:  to Practice Owner');
INSERT INTO "history" VALUES(57,'2026-12-25T12:46:32',4,'Practice Manager','vendor',1,'Added','Example Solar Traders');
INSERT INTO "history" VALUES(58,'2026-12-25T12:46:32',4,'Practice Manager','vendor',2,'Added','Sample Security Systems');
INSERT INTO "history" VALUES(59,'2026-12-25T12:46:32',4,'Practice Manager','vendor',3,'Added','Model Fixing Works');
INSERT INTO "history" VALUES(60,'2026-12-25T12:46:32',4,'Practice Manager','project',1,'Plan made','9 tasks');
INSERT INTO "history" VALUES(61,'2026-12-25T12:46:32',4,'Practice Manager','task',1,'Done','100%');
INSERT INTO "history" VALUES(62,'2026-12-25T12:46:32',4,'Practice Manager','task',2,'Done','100%');
INSERT INTO "history" VALUES(63,'2026-12-25T12:46:32',4,'Practice Manager','task',3,'Done','100%');
INSERT INTO "history" VALUES(64,'2026-12-25T12:46:32',4,'Practice Manager','task',4,'In Progress','40%');
INSERT INTO "history" VALUES(65,'2026-12-25T12:46:32',4,'Practice Manager','project',1,'Material planned','1 from the order');
INSERT INTO "history" VALUES(66,'2026-12-25T12:46:32',4,'Practice Manager','po',1,'Started','VA/PO/26-27/001');
INSERT INTO "history" VALUES(67,'2026-12-25T12:46:32',4,'Practice Manager','po',1,'Sent for approval','₹5,00,000 or more before GST');
INSERT INTO "history" VALUES(68,'2026-12-25T12:46:32',1,'Practice Owner','po',1,'Approved','');
INSERT INTO "history" VALUES(69,'2026-12-25T12:46:32',4,'Practice Manager','po',1,'Sent','');
INSERT INTO "history" VALUES(70,'2026-12-25T12:46:32',5,'Practice Site','po',1,'Part Received','');
INSERT INTO "history" VALUES(71,'2026-12-25T12:46:32',6,'Practice Accounts','vbill',1,'Entered','ES/204 from Example Solar Traders');
INSERT INTO "history" VALUES(72,'2026-12-25T12:46:32',6,'Practice Accounts','vbill',1,'Posted','');
INSERT INTO "history" VALUES(73,'2026-12-25T12:46:32',4,'Practice Manager','project',2,'Plan made','9 tasks');
INSERT INTO "history" VALUES(74,'2026-12-25T12:46:32',4,'Practice Manager','task',10,'Done','100%');
INSERT INTO "history" VALUES(75,'2026-12-25T12:46:32',4,'Practice Manager','task',11,'Done','100%');
INSERT INTO "history" VALUES(76,'2026-12-25T12:46:32',4,'Practice Manager','task',12,'Held Up','40%. Makes not approved yet');
INSERT INTO "history" VALUES(77,'2026-12-25T12:46:32',4,'Practice Manager','project',2,'Material planned','1 from the order');
INSERT INTO "history" VALUES(78,'2026-12-25T12:46:32',4,'Practice Manager','po',2,'Started','VA/PO/26-27/002');
INSERT INTO "history" VALUES(79,'2026-12-25T12:46:32',4,'Practice Manager','po',2,'Approved within the limits','');
INSERT INTO "history" VALUES(80,'2026-12-25T12:46:32',5,'Practice Site','project',1,'Measured','1 item on 22-Dec-2026');
INSERT INTO "history" VALUES(81,'2026-12-25T12:46:32',5,'Practice Site','project',1,'Site diary','22-Dec-2026');
INSERT INTO "history" VALUES(82,'2026-12-25T12:46:32',5,'Practice Site','project',1,'Site diary','23-Dec-2026');
INSERT INTO "history" VALUES(83,'2026-12-25T12:46:32',4,'Practice Manager','snag',1,'Raised','Clamp loose on row 3');
INSERT INTO "history" VALUES(84,'2026-12-25T12:46:32',4,'Practice Manager','change',1,'Started','');
INSERT INTO "history" VALUES(85,'2026-12-25T12:46:32',6,'Practice Accounts','money',1,'Entered','Trial Foods, ₹4,00,000');
INSERT INTO "history" VALUES(86,'2026-12-25T12:46:32',6,'Practice Accounts','money',1,'Posted','');
INSERT INTO "history" VALUES(87,'2026-12-25T12:46:32',4,'Practice Manager','invoice',1,'Started','');
INSERT INTO "history" VALUES(88,'2026-12-25T12:46:32',6,'Practice Accounts','invoice',1,'Issued','VA/26-27/0001');
INSERT INTO "history" VALUES(89,'2026-12-25T12:46:32',6,'Practice Accounts','project',1,'Billed','VA/26-27/0001, ₹5,34,392.37 before GST');
INSERT INTO "history" VALUES(90,'2026-12-25T12:46:32',6,'Practice Accounts','money',2,'Entered','Example Solar Traders, ₹1,50,000');
INSERT INTO "history" VALUES(91,'2026-12-25T12:46:32',6,'Practice Accounts','money',3,'Entered','Office rent, ₹35,000');
INSERT INTO "history" VALUES(92,'2026-12-25T12:46:32',6,'Practice Accounts','money',3,'Posted','');
INSERT INTO "history" VALUES(93,'2026-12-25T12:46:32',6,'Practice Accounts','books',0,'Bank statement read','3 new lines, 2 matched by themselves');
INSERT INTO "history" VALUES(94,'2026-12-25T12:46:32',4,'Practice Manager','po',3,'Started','VA/WO/26-27/001');
INSERT INTO "history" VALUES(95,'2026-12-25T12:46:32',5,'Practice Site','site_day',1,'File added','roof.jpg');
CREATE TABLE invoice_lines (
  id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id), pos INTEGER NOT NULL, order_line_id INTEGER REFERENCES order_lines(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, hsn TEXT NOT NULL, unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL, amount INTEGER NOT NULL);
INSERT INTO "invoice_lines" VALUES(1,1,0,1,'re',3001,'1.01 Rooftop solar, 550 Wp panel with structure','8541','nos.','27','19792.31','18',53439237);
CREATE TABLE invoices (
  id INTEGER PRIMARY KEY, number TEXT UNIQUE, kind TEXT NOT NULL, project_id INTEGER NOT NULL REFERENCES projects(id), against_id INTEGER REFERENCES invoices(id), customer TEXT NOT NULL,
  dated TEXT NOT NULL, due TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, taxable INTEGER NOT NULL DEFAULT 0, cgst INTEGER NOT NULL DEFAULT 0, sgst INTEGER NOT NULL DEFAULT 0,
  igst INTEGER NOT NULL DEFAULT 0, round_off INTEGER NOT NULL DEFAULT 0, grand INTEGER NOT NULL DEFAULT 0, retention INTEGER NOT NULL DEFAULT 0, advance INTEGER NOT NULL DEFAULT 0,
  retention_due TEXT NOT NULL DEFAULT '', irn TEXT NOT NULL DEFAULT '', ack_no TEXT NOT NULL DEFAULT '', ack_at TEXT NOT NULL DEFAULT '', qr TEXT NOT NULL DEFAULT '',
  owner_id INTEGER NOT NULL REFERENCES users(id), issued_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "invoices" VALUES(1,'VA/26-27/0001','Invoice',1,NULL,'{"name": "Trial Foods", "gstin": "", "state_code": "29", "address": "Plot 1, Example Road", "city": "Bengaluru", "pin": "560001", "contact": "Plant manager", "phone": "", "email": "", "pos": "36"}','2026-12-23','2027-01-22','','Issued',53439237,4809531,4809531,0,1,63058300,2671961,10000000,'2027-10-21','','','','',4,6,'2026-12-25T12:46:32',2,'2026-12-25T12:46:32');
CREATE TABLE items (
  id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, line TEXT NOT NULL, unit TEXT NOT NULL,
  make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '', gst_pct TEXT NOT NULL, parts TEXT NOT NULL DEFAULT '[]',
  wastage_pct TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL, margin_pct TEXT NOT NULL, priced_on TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "items" VALUES(1,'INT-GYP-01','Gypsum partition, 75 mm, both sides boarded','in','sq m','Saint-Gobain','','18','[{"name": "Boards and channels", "kind": "Material", "amount": "760"}, {"name": "Fixing labour", "kind": "Labour", "amount": "310"}]','5','1108.00','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(2,'INT-CEI-01','Mineral fibre ceiling, 600 x 600','in','sq m','Armstrong','','18','[{"name": "Tiles and grid", "kind": "Material", "amount": "780"}, {"name": "Fixing labour", "kind": "Labour", "amount": "125"}]','4','936.20','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(3,'INT-WS-01','Workstation, 1200 x 600, with screen and pedestal','in','nos.','','','18','[{"name": "Board and hardware", "kind": "Material", "amount": "9400"}, {"name": "Making", "kind": "Labour", "amount": "2600"}, {"name": "Transport", "kind": "Transport", "amount": "500"}]','3','12782.00','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(4,'ELV-CAT6A','CAT6A data point, complete with face plate','it','nos.','CommScope','','18','[{"name": "Cable, jack and plate", "kind": "Material", "amount": "2150"}, {"name": "Laying and testing", "kind": "Labour", "amount": "520"}]','5','2777.50','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(5,'ELV-CAM-01','IP dome camera, 4 MP, with bracket','it','nos.','Honeywell','','18','[{"name": "Camera", "kind": "Material", "amount": "6400"}, {"name": "Fixing", "kind": "Labour", "amount": "450"}]','0','6850.00','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(6,'REN-SOL-01','Rooftop solar, 550 Wp panel with structure','re','nos.','Waaree','','18','[{"name": "Panel and structure", "kind": "Material", "amount": "13800"}, {"name": "Fixing", "kind": "Labour", "amount": "1500"}]','1','15438.00','22','2026-12-25',1,1,'2026-12-25T12:46:32');
INSERT INTO "items" VALUES(7,'CON-DES-01','Design consultant, one day','co','days','','','18','[{"name": "Consultant", "kind": "Labour", "amount": "7000"}]','0','7000.00','22','2026-12-25',1,1,'2026-12-25T12:46:32');
CREATE TABLE measures (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), order_line_id INTEGER NOT NULL REFERENCES order_lines(id), day TEXT NOT NULL,
  qty TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
INSERT INTO "measures" VALUES(1,1,1,'2026-12-22','36','Block A roof',5,'2026-12-25T12:46:32');
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "meta" VALUES('schema','3');
CREATE TABLE money_for (
  id INTEGER PRIMARY KEY, money_id INTEGER NOT NULL REFERENCES moneys(id), doc_kind TEXT NOT NULL, doc_id INTEGER, line TEXT NOT NULL DEFAULT '', account INTEGER, amount INTEGER NOT NULL);
INSERT INTO "money_for" VALUES(1,1,'advance',1,'',NULL,40000000);
INSERT INTO "money_for" VALUES(2,2,'vbill',1,'',NULL,15000000);
INSERT INTO "money_for" VALUES(3,3,'spend',NULL,'hq',5101,3500000);
CREATE TABLE moneys (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, party_kind TEXT NOT NULL, party_id INTEGER, project_id INTEGER REFERENCES projects(id), dated TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), amount INTEGER NOT NULL, tds INTEGER NOT NULL DEFAULT 0, gst_tds INTEGER NOT NULL DEFAULT 0, mode TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, entered_by INTEGER NOT NULL REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "moneys" VALUES(1,'VA/RC/26-27/001','Receipt','customer',4,1,'2026-12-05',2402,40000000,0,0,'Bank transfer','UTR00451','','Posted',6,NULL,'2026-12-25T12:46:32',2,'2026-12-25T12:46:32');
INSERT INTO "moneys" VALUES(2,'VA/PY/26-27/001','Payment','vendor',1,NULL,'2026-12-24',2402,15000000,0,0,'Bank transfer','UTR00502','','Waiting For Approval',6,NULL,'2026-12-25T12:46:32',1,'2026-12-25T12:46:32');
INSERT INTO "moneys" VALUES(3,'VA/PY/26-27/002','Payment','',NULL,NULL,'2026-12-24',2402,3500000,0,0,'Bank transfer','UTR00503','Office rent','Posted',6,NULL,'2026-12-25T12:46:32',2,'2026-12-25T12:46:32');
CREATE TABLE needs (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), order_line_id INTEGER REFERENCES order_lines(id), line TEXT NOT NULL, descr TEXT NOT NULL,
  unit TEXT NOT NULL, qty TEXT NOT NULL, on_site TEXT NOT NULL, lead_days INTEGER NOT NULL, order_by TEXT NOT NULL, cost TEXT NOT NULL DEFAULT '0',
  dropped INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "needs" VALUES(1,1,1,'re','Rooftop solar, 550 Wp panel with structure','nos.','110','2027-01-05',14,'2026-12-17','15438.00',0,1,'2026-12-25T12:46:32');
INSERT INTO "needs" VALUES(2,2,2,'it','IP dome camera, 4 MP, with bracket','nos.','150','2026-12-19',14,'2026-11-30','6850.00',0,1,'2026-12-25T12:46:32');
CREATE TABLE notes (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, ref_id INTEGER NOT NULL, at TEXT NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), text TEXT NOT NULL,
  for_id INTEGER REFERENCES users(id), closed_at TEXT NOT NULL DEFAULT '');
CREATE TABLE order_lines (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), change_id INTEGER REFERENCES changes(id), pos INTEGER NOT NULL,
  line TEXT NOT NULL, part TEXT NOT NULL DEFAULT '', no TEXT NOT NULL, descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, cost TEXT NOT NULL, gst_pct TEXT NOT NULL, disc_pct TEXT NOT NULL DEFAULT '0');
INSERT INTO "order_lines" VALUES(1,1,NULL,1,'re','Supply and fixing','1.01','Rooftop solar, 550 Wp panel with structure','Waaree','','nos.','110','19792.31','15438.00','18','0');
INSERT INTO "order_lines" VALUES(2,2,NULL,1,'it','Supply and fixing','1.01','IP dome camera, 4 MP, with bracket','Honeywell','','nos.','150','8782.05','6850.00','18','0');
CREATE TABLE pcs (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE, added_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL, seen_at TEXT, removed_at TEXT, removed_by INTEGER REFERENCES users(id));
CREATE TABLE po_lines (
  id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL REFERENCES pos(id), pos INTEGER NOT NULL, need_id INTEGER REFERENCES needs(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, hsn TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL);
INSERT INTO "po_lines" VALUES(1,1,0,1,'re',4005,'Rooftop solar, 550 Wp panel with structure','','nos.','55','12350.4','0');
INSERT INTO "po_lines" VALUES(2,2,0,2,'it',4001,'IP dome camera, 4 MP, with bracket','','nos.','75','5480','18');
INSERT INTO "po_lines" VALUES(3,3,0,NULL,'re',4101,'Fixing panels and structure','','nos.','55','650','0');
CREATE TABLE pos (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, vendor_id INTEGER NOT NULL REFERENCES vendors(id), project_id INTEGER REFERENCES projects(id),
  dated TEXT NOT NULL, due TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', terms TEXT NOT NULL DEFAULT '', retention_pct TEXT NOT NULL DEFAULT '0', status TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', needs_ok TEXT NOT NULL DEFAULT '', taxable INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0, grand INTEGER NOT NULL DEFAULT 0,
  owner_id INTEGER NOT NULL REFERENCES users(id), submitted_by INTEGER REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "pos" VALUES(1,'VA/PO/26-27/001','Purchase',1,1,'2026-12-07','2026-12-25','Hyderabad','1. Quote this order number on the challan and the bill.
2. Goods are accepted after checking at site. Rejected goods are taken back at your cost.
3. Payment is counted from the date of the correct bill or of receipt, whichever is later.','0','Part Received','','₹5,00,000 or more before GST',67927200,0,67927200,4,4,1,'2026-12-25T12:46:32',5,'2026-12-25T12:46:32');
INSERT INTO "pos" VALUES(2,'VA/PO/26-27/002','Purchase',2,2,'2026-12-07','2026-12-23','Hyderabad','1. Quote this order number on the challan and the bill.
2. Goods are accepted after checking at site. Rejected goods are taken back at your cost.
3. Payment is counted from the date of the correct bill or of receipt, whichever is later.','0','Approved','','',41100000,7398000,48498000,4,4,NULL,'2026-12-25T12:46:32',2,'2026-12-25T12:46:32');
INSERT INTO "pos" VALUES(3,'VA/WO/26-27/001','Work',3,1,'2026-12-25','2027-01-14','','','5','Draft','','',3575000,0,3575000,4,NULL,NULL,'2026-12-25T12:46:32',1,'2026-12-25T12:46:32');
CREATE TABLE projects (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, quote_id INTEGER NOT NULL UNIQUE REFERENCES quotes(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '', po_number TEXT NOT NULL,
  po_date TEXT NOT NULL, handover TEXT NOT NULL, manager_id INTEGER NOT NULL REFERENCES users(id), value INTEGER NOT NULL,
  budget INTEGER NOT NULL, status TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, extra_value INTEGER NOT NULL DEFAULT 0, extra_budget INTEGER NOT NULL DEFAULT 0, retention_pct TEXT NOT NULL DEFAULT '0', pay_days INTEGER NOT NULL DEFAULT 30);
INSERT INTO "projects" VALUES(1,'VA/P/26-27/001',4,4,'Rooftop solar, 60 kWp','Hyderabad','PO/103','2026-12-01','2027-02-08',4,217715410,169818000,'Live',1,'2026-12-25T12:46:32',0,0,'5',30);
INSERT INTO "projects" VALUES(2,'VA/P/26-27/002',5,1,'Nurse call and CCTV','Hyderabad','PO/105','2026-12-01','2027-01-26',4,131730750,102750000,'Live',1,'2026-12-25T12:46:32',0,0,'0',30);
CREATE TABLE quote_lines (
  id INTEGER PRIMARY KEY, quote_id INTEGER NOT NULL REFERENCES quotes(id), pos INTEGER NOT NULL, kind TEXT NOT NULL,
  line TEXT NOT NULL DEFAULT '', no TEXT NOT NULL DEFAULT '', descr TEXT NOT NULL, make TEXT NOT NULL DEFAULT '', hsn TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL DEFAULT '', qty TEXT NOT NULL DEFAULT '0', cost TEXT NOT NULL DEFAULT '0', rate TEXT NOT NULL DEFAULT '0',
  gst_pct TEXT NOT NULL DEFAULT '0', parts TEXT NOT NULL DEFAULT '[]', wastage_pct TEXT NOT NULL DEFAULT '0',
  item_id INTEGER REFERENCES items(id), UNIQUE(quote_id, pos));
INSERT INTO "quote_lines" VALUES(1,1,0,'section','in','1','Partitions and ceiling','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(2,1,1,'item','in','1.01','Gypsum partition, 75 mm, both sides boarded','Saint-Gobain','','sq m','420','1108.00','1420.51','18','[{"name": "Boards and channels", "kind": "Material", "amount": "760"}, {"name": "Fixing labour", "kind": "Labour", "amount": "310"}]','5',1);
INSERT INTO "quote_lines" VALUES(3,1,2,'item','in','1.02','Mineral fibre ceiling, 600 x 600','Armstrong','','sq m','610','936.20','1200.26','18','[{"name": "Tiles and grid", "kind": "Material", "amount": "780"}, {"name": "Fixing labour", "kind": "Labour", "amount": "125"}]','4',2);
INSERT INTO "quote_lines" VALUES(4,1,3,'item','in','1.03','Workstation, 1200 x 600, with screen and pedestal','','','nos.','48','12782.00','16387.18','18','[{"name": "Board and hardware", "kind": "Material", "amount": "9400"}, {"name": "Making", "kind": "Labour", "amount": "2600"}, {"name": "Transport", "kind": "Transport", "amount": "500"}]','3',3);
INSERT INTO "quote_lines" VALUES(5,1,4,'section','it','2','Networking','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(6,1,5,'item','it','2.01','CAT6A data point, complete with face plate','CommScope','','nos.','96','2777.50','2950','18','[{"name": "Cable, jack and plate", "kind": "Material", "amount": "2150"}, {"name": "Laying and testing", "kind": "Labour", "amount": "520"}]','5',4);
INSERT INTO "quote_lines" VALUES(7,1,6,'item','it','2.02','IP dome camera, 4 MP, with bracket','Honeywell','','nos.','12','6850.00','8782.05','18','[{"name": "Camera", "kind": "Material", "amount": "6400"}, {"name": "Fixing", "kind": "Labour", "amount": "450"}]','0',5);
INSERT INTO "quote_lines" VALUES(8,2,0,'section','in','1','Reception','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(9,2,1,'item','in','1.01','Gypsum partition, 75 mm, both sides boarded','Saint-Gobain','','sq m','160','1108.00','1240','18','[{"name": "Boards and channels", "kind": "Material", "amount": "760"}, {"name": "Fixing labour", "kind": "Labour", "amount": "310"}]','5',1);
INSERT INTO "quote_lines" VALUES(10,2,2,'item','in','1.02','Mineral fibre ceiling, 600 x 600','Armstrong','','sq m','220','936.20','1200.26','18','[{"name": "Tiles and grid", "kind": "Material", "amount": "780"}, {"name": "Fixing labour", "kind": "Labour", "amount": "125"}]','4',2);
INSERT INTO "quote_lines" VALUES(11,2,3,'item','in','1.03','Workstation, 1200 x 600, with screen and pedestal','','','nos.','14','12782.00','16387.18','18','[{"name": "Board and hardware", "kind": "Material", "amount": "9400"}, {"name": "Making", "kind": "Labour", "amount": "2600"}, {"name": "Transport", "kind": "Transport", "amount": "500"}]','3',3);
INSERT INTO "quote_lines" VALUES(12,3,0,'section','it','1','Data points','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(13,3,1,'item','it','1.01','CAT6A data point, complete with face plate','CommScope','','nos.','380','2777.50','3560.9','18','[{"name": "Cable, jack and plate", "kind": "Material", "amount": "2150"}, {"name": "Laying and testing", "kind": "Labour", "amount": "520"}]','5',4);
INSERT INTO "quote_lines" VALUES(14,3,2,'item','it','1.02','IP dome camera, 4 MP, with bracket','Honeywell','','nos.','24','6850.00','8782.05','18','[{"name": "Camera", "kind": "Material", "amount": "6400"}, {"name": "Fixing", "kind": "Labour", "amount": "450"}]','0',5);
INSERT INTO "quote_lines" VALUES(15,4,0,'section','re','1','Supply and fixing','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(16,4,1,'item','re','1.01','Rooftop solar, 550 Wp panel with structure','Waaree','','nos.','110','15438.00','19792.31','18','[{"name": "Panel and structure", "kind": "Material", "amount": "13800"}, {"name": "Fixing", "kind": "Labour", "amount": "1500"}]','1',6);
INSERT INTO "quote_lines" VALUES(17,5,0,'section','it','1','Supply and fixing','','','','0','0','0','0','[]','0',NULL);
INSERT INTO "quote_lines" VALUES(18,5,1,'item','it','1.01','IP dome camera, 4 MP, with bracket','Honeywell','','nos.','150','6850.00','8782.05','18','[{"name": "Camera", "kind": "Material", "amount": "6400"}, {"name": "Fixing", "kind": "Labour", "amount": "450"}]','0',5);
CREATE TABLE quotes (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, enquiry_id INTEGER REFERENCES enquiries(id),
  customer_id INTEGER NOT NULL REFERENCES customers(id), customer TEXT NOT NULL, title TEXT NOT NULL, site TEXT NOT NULL DEFAULT '',
  dated TEXT NOT NULL, valid_until TEXT NOT NULL, terms TEXT NOT NULL DEFAULT '', disc_pct TEXT NOT NULL DEFAULT '0',
  status TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', needs TEXT NOT NULL DEFAULT '', owner_id INTEGER NOT NULL REFERENCES users(id),
  submitted_by INTEGER REFERENCES users(id), approved_by INTEGER REFERENCES users(id), follow_up TEXT NOT NULL DEFAULT '',
  status_at TEXT NOT NULL, total_cost INTEGER NOT NULL DEFAULT 0, taxable INTEGER NOT NULL DEFAULT 0, tax INTEGER NOT NULL DEFAULT 0,
  grand INTEGER NOT NULL DEFAULT 0, returned INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
  UNIQUE(number, version));
INSERT INTO "quotes" VALUES(1,'VA/Q/26-27/001',1,1,1,'{"name": "Example Hospitals", "gstin": "", "state_code": "36", "address": "Plot 1, Example Road", "contact": "Facilities head", "phone": "", "email": ""}','Third floor fit-out','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Draft','','',3,NULL,NULL,'','2026-12-25T12:46:32',199881800,250394204,45070956,295465200,0,2,'2026-12-25T12:46:32');
INSERT INTO "quotes" VALUES(2,'VA/Q/26-27/002',1,2,2,'{"name": "Sample Software Park", "gstin": "", "state_code": "36", "address": "Plot 1, Example Road", "contact": "Projects", "phone": "", "email": ""}','Reception and meeting rooms','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Waiting For Approval','','1 item below 15% margin: 1.01',3,3,NULL,'','2026-12-25T12:46:32',56219200,69187772,12453798,81641600,0,3,'2026-12-25T12:46:32');
INSERT INTO "quotes" VALUES(3,'VA/Q/26-27/003',1,3,3,'{"name": "Model College of Engineering", "gstin": "", "state_code": "37", "address": "Plot 1, Example Road", "contact": "Registrar", "phone": "", "email": ""}','Campus network, block B','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Sent','','',3,3,NULL,'2026-12-22','2026-12-25T12:46:32',121985000,156391120,28150402,184541500,0,4,'2026-12-25T12:46:32');
INSERT INTO "quotes" VALUES(4,'VA/Q/26-27/004',1,4,4,'{"name": "Trial Foods", "gstin": "", "state_code": "29", "address": "Plot 1, Example Road", "contact": "Plant manager", "phone": "", "email": ""}','Rooftop solar, 60 kWp','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Won','','',3,3,NULL,'','2026-12-25T12:46:32',169818000,217715410,39188774,256904200,0,5,'2026-12-25T12:46:32');
INSERT INTO "quotes" VALUES(5,'VA/Q/26-27/005',1,6,1,'{"name": "Example Hospitals", "gstin": "", "state_code": "36", "address": "Plot 1, Example Road", "contact": "Facilities head", "phone": "", "email": ""}','Nurse call and CCTV','Hyderabad','2026-12-25','2027-01-24','1. Prices are valid until the date shown above.
2. GST is charged as shown and at the rate in force on the bill date.
3. Payment: 30% with the order, balance against running bills within 30 days.
4. Extra work is done only after written approval, at the rates in this quotation.','0','Won','','',3,3,NULL,'','2026-12-25T12:46:32',102750000,131730750,23711536,155442300,0,5,'2026-12-25T12:46:32');
CREATE TABLE series (key TEXT PRIMARY KEY, next INTEGER NOT NULL);
INSERT INTO "series" VALUES('enquiry:26-27',8);
INSERT INTO "series" VALUES('quote:26-27',6);
INSERT INTO "series" VALUES('project:26-27',3);
INSERT INTO "series" VALUES('po:26-27',3);
INSERT INTO "series" VALUES('grn:26-27',2);
INSERT INTO "series" VALUES('vbill:26-27',2);
INSERT INTO "series" VALUES('entry:26-27',5);
INSERT INTO "series" VALUES('change:26-27',2);
INSERT INTO "series" VALUES('receipt:26-27',2);
INSERT INTO "series" VALUES('invoice:26-27',2);
INSERT INTO "series" VALUES('payment:26-27',3);
INSERT INTO "series" VALUES('work:26-27',2);
CREATE TABLE sessions (
  token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), csrf TEXT NOT NULL,
  created_at TEXT NOT NULL, seen_at TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "settings" VALUES('company','{"name": "VijethaArc Synergies Private Limited", "gstin": "36AAMCV3708M1ZS", "cin": "U62099TS2026PTC218167", "city": "Hyderabad", "pin": "501301", "address": "2nd Floor, Plot no. 2A-3B, Kommu Valley, Near Silver Oak Bungalows, Cherlapally, Hyderabad - 501301", "phone": "", "email": "", "signatory": "Practice Owner", "bank": ""}');
CREATE TABLE site_days (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), day TEXT NOT NULL, people INTEGER NOT NULL DEFAULT 0, weather TEXT NOT NULL DEFAULT '',
  work TEXT NOT NULL, held_by TEXT NOT NULL DEFAULT '', held TEXT NOT NULL DEFAULT '', days_lost TEXT NOT NULL DEFAULT '0', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
INSERT INTO "site_days" VALUES(1,1,'2026-12-22',9,'Clear','Structure fixed on Block A. 36 panels placed.','','','0',5,'2026-12-25T12:46:32');
INSERT INTO "site_days" VALUES(2,1,'2026-12-23',4,'Rain','Cable tray only.','Weather','Rain from noon','0.5',5,'2026-12-25T12:46:32');
CREATE TABLE snags (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), title TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', line TEXT NOT NULL,
  owner_id INTEGER NOT NULL REFERENCES users(id), due TEXT NOT NULL, status TEXT NOT NULL, raised_by INTEGER NOT NULL REFERENCES users(id),
  fixed_by INTEGER REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "snags" VALUES(1,1,'Clamp loose on row 3','Block A roof','re',5,'2026-12-26','Open',4,NULL,1,'2026-12-25T12:46:32');
CREATE TABLE stock_moves (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), po_line_id INTEGER NOT NULL REFERENCES po_lines(id), kind TEXT NOT NULL, qty TEXT NOT NULL,
  day TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE TABLE task_links (task_id INTEGER NOT NULL REFERENCES tasks(id), waits_for INTEGER NOT NULL REFERENCES tasks(id), PRIMARY KEY (task_id, waits_for));
INSERT INTO "task_links" VALUES(3,2);
INSERT INTO "task_links" VALUES(4,3);
INSERT INTO "task_links" VALUES(5,4);
INSERT INTO "task_links" VALUES(6,5);
INSERT INTO "task_links" VALUES(7,6);
INSERT INTO "task_links" VALUES(8,7);
INSERT INTO "task_links" VALUES(9,8);
INSERT INTO "task_links" VALUES(12,11);
INSERT INTO "task_links" VALUES(13,12);
INSERT INTO "task_links" VALUES(14,13);
INSERT INTO "task_links" VALUES(15,14);
INSERT INTO "task_links" VALUES(16,15);
INSERT INTO "task_links" VALUES(17,16);
INSERT INTO "task_links" VALUES(18,17);
CREATE TABLE tasks (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id), phase TEXT NOT NULL, title TEXT NOT NULL, line TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT 'Task', owner_id INTEGER REFERENCES users(id), team TEXT NOT NULL DEFAULT '', start TEXT NOT NULL, finish TEXT NOT NULL,
  base_start TEXT NOT NULL DEFAULT '', base_finish TEXT NOT NULL DEFAULT '', done_pct INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, held TEXT NOT NULL DEFAULT '',
  checklist TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT '', pos INTEGER NOT NULL DEFAULT 0, done_at TEXT NOT NULL DEFAULT '',
  rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "tasks" VALUES(1,1,'Design And Approvals','Kick-off with the customer','','Milestone',4,'','2026-12-01','2026-12-01','2026-12-01','2026-12-01',100,'Done','','[]','',10,'2026-12-01',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(2,1,'Design And Approvals','Site survey and layout frozen','re','Site Visit',4,'','2026-12-01','2026-12-05','2026-12-01','2026-12-05',100,'Done','','[{"t": "Roof strength checked", "ok": true}, {"t": "Shadow study done", "ok": true}]','',20,'2026-12-05',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(3,1,'Design And Approvals','Power company approval','re','Customer Approval',4,'','2026-12-07','2026-12-19','2026-12-07','2026-12-19',100,'Done','','[{"t": "Application filed", "ok": true}, {"t": "Approval received", "ok": true}]','',30,'2026-12-19',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(4,1,'Material','Order modules, inverter and structure','re','Task',4,'','2026-12-21','2027-01-04','2026-12-21','2027-01-04',40,'In Progress','','[]','',40,'',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(5,1,'Site Work','Structure','re','Task',5,'','2027-01-05','2027-01-13','2027-01-05','2027-01-13',0,'Not Started','','[]','',50,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(6,1,'Site Work','Modules and wiring','re','Task',5,'','2027-01-14','2027-01-25','2027-01-14','2027-01-25',0,'Not Started','','[{"t": "Earthing tested", "ok": false}]','',60,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(7,1,'Site Work','Inspection and net meter','re','Inspection',5,'','2027-01-27','2027-02-04','2027-01-27','2027-02-04',0,'Not Started','','[{"t": "Inspection passed", "ok": false}, {"t": "Net meter fitted", "ok": false}]','',70,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(8,1,'Handover','Commissioning report','re','Task',4,'','2027-02-05','2027-02-08','2027-02-05','2027-02-08',0,'Not Started','','[]','',80,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(9,1,'Handover','Handover to the customer','','Milestone',4,'','2027-02-08','2027-02-08','2027-02-08','2027-02-08',0,'Not Started','','[{"t": "Handover certificate signed", "ok": false}]','',90,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(10,2,'Design And Approvals','Kick-off with the customer','','Milestone',4,'','2026-12-01','2026-12-01','2026-12-01','2026-12-01',100,'Done','','[]','',10,'2026-12-01',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(11,2,'Design And Approvals','Drawings and makes approved','it','Customer Approval',4,'','2026-12-01','2026-12-08','2026-12-01','2026-12-08',100,'Done','','[{"t": "Layouts approved", "ok": true}, {"t": "Makes approved", "ok": true}, {"t": "Network plan agreed", "ok": true}]','',20,'2026-12-08',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(12,2,'Material','Order equipment and cables','it','Task',4,'','2026-12-09','2026-12-18','2026-12-09','2026-12-18',40,'Held Up','Makes not approved yet','[]','',30,'',2,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(13,2,'Site Work','Conduits and trays','it','Task',5,'','2026-12-19','2026-12-28','2026-12-19','2026-12-28',0,'Not Started','','[]','',40,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(14,2,'Site Work','Cabling and termination','it','Task',5,'','2026-12-29','2027-01-06','2026-12-29','2027-01-06',0,'Not Started','','[{"t": "Cables labelled at both ends", "ok": false}]','',50,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(15,2,'Site Work','Equipment installation','it','Task',5,'','2027-01-07','2027-01-14','2027-01-07','2027-01-14',0,'Not Started','','[{"t": "Serial numbers noted", "ok": false}]','',60,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(16,2,'Site Work','Testing and commissioning','it','Inspection',5,'','2027-01-15','2027-01-21','2027-01-15','2027-01-21',0,'Not Started','','[{"t": "Test sheets filled", "ok": false}, {"t": "Customer witnessed", "ok": false}]','',70,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(17,2,'Handover','As-builts, manuals and training','it','Task',4,'','2027-01-22','2027-01-25','2027-01-22','2027-01-25',0,'Not Started','','[{"t": "As-built drawings", "ok": false}, {"t": "Manuals", "ok": false}, {"t": "Training done", "ok": false}, {"t": "Warranty dates given", "ok": false}]','',80,'',1,'2026-12-25T12:46:32');
INSERT INTO "tasks" VALUES(18,2,'Handover','Handover to the customer','','Milestone',4,'','2027-01-25','2027-01-25','2027-01-25','2027-01-25',0,'Not Started','','[{"t": "Handover certificate signed", "ok": false}]','',90,'',1,'2026-12-25T12:46:32');
CREATE TABLE users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL, role TEXT NOT NULL,
  pw_hash TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1,
  fails INTEGER NOT NULL DEFAULT 0, locked_until TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);
INSERT INTO "users" VALUES(1,'owner','Practice Owner','Owner','scrypt:32768:8:1$peQD4CKIoeTqmISw$d7be7a63b85df1dae0633c977f464617db6558e49f9ba55165229301fd85963c62f7875b6c57fac5486336fc8bce47fc22491bdb2cf76713e3713e0177631f28',0,1,0,'','','2026-12-25T12:46:31');
INSERT INTO "users" VALUES(2,'admin','Practice Admin','Admin','scrypt:32768:8:1$iUSbKq3xj57sGhWd$c460569a68dfb74bb28c492bf23e00b0c31d56fd82e08cd1dbe96c5c90f114c93de5341ae77039fbf74597ad45ead8b2c275b14345ed4de19ee1cdd009bd4cfc',0,1,0,'','','2026-12-25T12:46:31');
INSERT INTO "users" VALUES(3,'sales','Practice Sales','Sales','scrypt:32768:8:1$pY6GXu1PIZl4f80y$e22ac8cdbdae929f4bb1bd1115a6dd84fcd28fc99fd7fee3a7a3b60f9f55adfca1154e42ffb25d178279b88df337f29a3944859a689782afcbdd12833ce98679',0,1,0,'','','2026-12-25T12:46:31');
INSERT INTO "users" VALUES(4,'manager','Practice Manager','Project Manager','scrypt:32768:8:1$phr8osreb39BlY99$e006f35352fe0cefeb96d00cdb8c8cc128bdaa46ff6b45899018464e0815b026f877559ce7994a9d140c28c01e2028ab29640d5b04e443330782f4cd02b993ba',0,1,0,'','','2026-12-25T12:46:32');
INSERT INTO "users" VALUES(5,'site','Practice Site','Site Engineer','scrypt:32768:8:1$Umfjst84eIauuZD2$ef1ebd1227582eb197ed64bddef4653274525f226051e153b6a48325b51bcdfed668b744801e315b1535b4db39653a4ca0da362db93a2878f19477829bcfcdc2',0,1,0,'','','2026-12-25T12:46:32');
INSERT INTO "users" VALUES(6,'accounts','Practice Accounts','Accountant','scrypt:32768:8:1$V27wcuwnrBhIP9bd$fff16f6e032719ccbbdb7921bf8c48897951d9d99887f840b0d117843fa3b385f3868835bff843a4a459de19ce17e63eeb01bfd85544a65d12aa75c98eca29cc',0,1,0,'','','2026-12-25T12:46:32');
CREATE TABLE vbill_lines (
  id INTEGER PRIMARY KEY, vbill_id INTEGER NOT NULL REFERENCES vbills(id), pos INTEGER NOT NULL, po_line_id INTEGER REFERENCES po_lines(id), line TEXT NOT NULL,
  account INTEGER NOT NULL REFERENCES accounts(code), descr TEXT NOT NULL, qty TEXT NOT NULL, rate TEXT NOT NULL, gst_pct TEXT NOT NULL, amount INTEGER NOT NULL);
INSERT INTO "vbill_lines" VALUES(1,1,0,1,'re',4005,'Rooftop solar, 550 Wp panel with structure','45','12350.4','0',55576800);
CREATE TABLE vbills (
  id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, vendor_id INTEGER NOT NULL REFERENCES vendors(id), po_id INTEGER REFERENCES pos(id), project_id INTEGER REFERENCES projects(id),
  bill_no TEXT NOT NULL COLLATE NOCASE, bill_date TEXT NOT NULL, fy TEXT NOT NULL, due TEXT NOT NULL, reverse_charge INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', needs_ok TEXT NOT NULL DEFAULT '', taxable INTEGER NOT NULL, cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL,
  total INTEGER NOT NULL, tds_kind TEXT NOT NULL DEFAULT '', tds INTEGER NOT NULL DEFAULT 0, retention INTEGER NOT NULL DEFAULT 0, payable INTEGER NOT NULL, in_2b TEXT NOT NULL DEFAULT '',
  entered_by INTEGER NOT NULL REFERENCES users(id), approved_by INTEGER REFERENCES users(id), status_at TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "vbills" VALUES(1,'VA/VB/26-27/001',1,1,1,'ES/204','2026-12-20','26-27','2027-01-19',0,'Posted','','',55576800,0,0,0,0,55576800,'',0,0,55576800,'',6,NULL,'2026-12-25T12:46:32',2,'2026-12-25T12:46:32');
CREATE TABLE vcredits (
  id INTEGER PRIMARY KEY, vbill_id INTEGER NOT NULL REFERENCES vbills(id), note_no TEXT NOT NULL, dated TEXT NOT NULL, reason TEXT NOT NULL, amount INTEGER NOT NULL,
  cgst INTEGER NOT NULL, sgst INTEGER NOT NULL, igst INTEGER NOT NULL, round_off INTEGER NOT NULL, total INTEGER NOT NULL, advance INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Posted',
  user_id INTEGER NOT NULL REFERENCES users(id), rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE vendors (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL, gstin TEXT NOT NULL DEFAULT '', state_code TEXT NOT NULL, address TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', msme TEXT NOT NULL DEFAULT '', tds_kind TEXT NOT NULL DEFAULT '',
  tds_pct TEXT NOT NULL DEFAULT '0', pay_days INTEGER NOT NULL DEFAULT 30, active INTEGER NOT NULL DEFAULT 1, rev INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
INSERT INTO "vendors" VALUES(1,'Example Solar Traders','Vendor','','36','','Sales desk','','','Small','','0',30,1,1,'2026-12-25T12:46:32');
INSERT INTO "vendors" VALUES(2,'Sample Security Systems','Vendor','29AAGCB7383J1Z4','29','','','','','','','0',45,1,1,'2026-12-25T12:46:32');
INSERT INTO "vendors" VALUES(3,'Model Fixing Works','Subcontractor','','36','','','','','','Contractors','1',15,1,1,'2026-12-25T12:46:32');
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
CREATE INDEX order_lines_project ON order_lines(project_id, pos);
CREATE INDEX changes_project ON changes(project_id);
CREATE INDEX tasks_project ON tasks(project_id, pos);
CREATE INDEX tasks_owner ON tasks(owner_id, status, finish);
CREATE INDEX notes_ref ON notes(kind, ref_id, id);
CREATE INDEX notes_for ON notes(for_id, closed_at);
CREATE INDEX files_ref ON files(kind, ref_id);
CREATE INDEX site_days_project ON site_days(project_id, day);
CREATE INDEX measures_line ON measures(order_line_id);
CREATE INDEX measures_project ON measures(project_id);
CREATE INDEX snags_project ON snags(project_id, status);
CREATE INDEX vendors_name ON vendors(name);
CREATE INDEX needs_project ON needs(project_id, order_by);
CREATE INDEX pos_status ON pos(status, due);
CREATE INDEX pos_project ON pos(project_id);
CREATE INDEX pos_vendor ON pos(vendor_id);
CREATE INDEX po_lines_po ON po_lines(po_id, pos);
CREATE INDEX po_lines_need ON po_lines(need_id);
CREATE INDEX grns_po ON grns(po_id);
CREATE INDEX grn_lines_line ON grn_lines(po_line_id);
CREATE INDEX stock_moves_project ON stock_moves(project_id, po_line_id);
CREATE UNIQUE INDEX vbills_once ON vbills(vendor_id, bill_no, fy) WHERE status <> 'Cancelled';
CREATE INDEX vbills_status ON vbills(status, due);
CREATE INDEX vbills_po ON vbills(po_id);
CREATE INDEX vbill_lines_bill ON vbill_lines(vbill_id, pos);
CREATE INDEX vbill_lines_po ON vbill_lines(po_line_id);
CREATE INDEX vcredits_bill ON vcredits(vbill_id);
CREATE INDEX invoices_project ON invoices(project_id);
CREATE INDEX invoices_status ON invoices(status, due);
CREATE INDEX invoice_lines_bill ON invoice_lines(invoice_id, pos);
CREATE INDEX invoice_lines_order ON invoice_lines(order_line_id);
CREATE INDEX moneys_party ON moneys(party_kind, party_id);
CREATE INDEX moneys_status ON moneys(status, dated);
CREATE INDEX money_for_money ON money_for(money_id);
CREATE INDEX money_for_doc ON money_for(doc_kind, doc_id);
CREATE INDEX entries_dated ON entries(dated);
CREATE INDEX entries_ref ON entries(kind, ref_id);
CREATE UNIQUE INDEX entries_reversed_once ON entries(reverses) WHERE reverses IS NOT NULL;
CREATE INDEX entry_lines_entry ON entry_lines(entry_id);
CREATE INDEX entry_lines_account ON entry_lines(account, line);
CREATE INDEX entry_lines_doc ON entry_lines(doc_kind, doc_id, account);
CREATE INDEX entry_lines_project ON entry_lines(project_id, account);
CREATE INDEX entry_lines_party ON entry_lines(party_kind, party_id, account);
CREATE UNIQUE INDEX bank_lines_once ON bank_lines(entry_line_id) WHERE entry_line_id IS NOT NULL;
CREATE TRIGGER entries_no_update BEFORE UPDATE ON entries BEGIN SELECT RAISE(ABORT, 'Entries cannot be changed'); END;
CREATE TRIGGER entries_no_delete BEFORE DELETE ON entries BEGIN SELECT RAISE(ABORT, 'Entries cannot be removed'); END;
CREATE TRIGGER entry_lines_no_update BEFORE UPDATE ON entry_lines BEGIN SELECT RAISE(ABORT, 'Entries cannot be changed'); END;
CREATE TRIGGER entry_lines_no_delete BEFORE DELETE ON entry_lines BEGIN SELECT RAISE(ABORT, 'Entries cannot be removed'); END;
CREATE TRIGGER invoices_locked BEFORE UPDATE OF number, kind, project_id, against_id, customer, dated, taxable, cgst, sgst, igst, round_off, grand, retention, advance ON invoices
  WHEN OLD.status <> 'Draft' BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoices_no_delete BEFORE DELETE ON invoices BEGIN SELECT RAISE(ABORT, 'Invoices are never removed'); END;
CREATE TRIGGER invoice_lines_ins BEFORE INSERT ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = NEW.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoice_lines_upd BEFORE UPDATE ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = OLD.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER invoice_lines_del BEFORE DELETE ON invoice_lines WHEN (SELECT status FROM invoices WHERE id = OLD.invoice_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'An issued invoice cannot be changed'); END;
CREATE TRIGGER po_lines_ins BEFORE INSERT ON po_lines WHEN (SELECT status FROM pos WHERE id = NEW.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER po_lines_upd BEFORE UPDATE ON po_lines WHEN (SELECT status FROM pos WHERE id = OLD.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER po_lines_del BEFORE DELETE ON po_lines WHEN (SELECT status FROM pos WHERE id = OLD.po_id) <> 'Draft'
  BEGIN SELECT RAISE(ABORT, 'Only a draft can be changed'); END;
CREATE TRIGGER vbills_locked BEFORE UPDATE OF vendor_id, po_id, bill_no, bill_date, taxable, cgst, sgst, igst, round_off, total, tds, retention, payable ON vbills
  BEGIN SELECT RAISE(ABORT, 'A vendor bill is cancelled and entered again, never changed'); END;
CREATE TRIGGER vcredits_locked BEFORE UPDATE OF vbill_id, note_no, dated, amount, cgst, sgst, igst, round_off, total, advance ON vcredits
  BEGIN SELECT RAISE(ABORT, 'A vendor credit note is cancelled and entered again, never changed'); END;
CREATE TRIGGER moneys_locked BEFORE UPDATE OF kind, party_kind, party_id, project_id, dated, account, amount, tds, gst_tds ON moneys
  BEGIN SELECT RAISE(ABORT, 'A payment is reversed and entered again, never changed'); END;
COMMIT;

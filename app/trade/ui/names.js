/* Apex v5.2.4: THE LIST OF PAGE NAMES. One name per page, used by the sidebar, search, page titles, saved views and
   Settings. To rename a page, change it here (and, for a report, in core: tests/test_v524.py checks that they agree).
   Each line: page key, name, then older names people may still type in search (separated by |). Keep one page per line. */
const PAGE_NAMES = {
  'leads': ['Leads & Pipeline', 'enquiries | opportunities'],
  'tenders': ['Tenders & Bank Guarantees', 'BG | EMD | bids'],
  'followups': ['Follow-ups', 'reminders'],
  'register': ['Quotations', 'Quotation Register | quotes | offers'],
  'orders': ['Sales Orders', 'Order Register | Order Workspace | customer PO | SO'],
  'orderview': ['Sales Order', ''],
  'dcs': ['Delivery Challans', 'DC | dispatch'],
  'mirs': ['Inspection Requests', 'MIR | Material Inspection Requests | material approval'],
  'projects': ['Project Cost Sheets', 'Project Cost | budget'],
  'masters:customer': ['Customers', 'Customer List | clients'],
  'cust360': ['Customer Timeline', 'statement | call notes'],
  'p2p': ['Purchase Overview', 'Purchasing Overview | Procurement'],
  'vqs': ['Vendor RFQs & Quotes', 'RFQ & Vendor Quote Register | Requests for Quotation | vendor quotations'],
  'pos': ['Vendor POs', 'PO Register | Purchase Orders'],
  'grns': ['Goods Received Notes', 'GRN | Goods Received | goods receipts'],
  'serials': ['Serial Numbers', ''],
  'vbills': ['Vendor Bills', 'purchase bills | supplier invoices'],
  'dns': ['Debit Notes to Vendors', 'Debit Notes'],
  'vpays': ['Payments to Vendors', 'vendor payments'],
  '#rep:payables': ['Payables & Ageing', 'trade payables'],
  'masters:vendor': ['Vendors', 'Vendor List | suppliers'],
  'bills:proforma': ['Proforma Invoices', 'PI | advance'],
  'bills:invoice': ['Tax Invoices', 'GST invoice | bills'],
  'bills:ra_bill': ['RA Bills', 'running account bills'],
  'bills:credit_note': ['Credit Notes', 'CN'],
  'bills:receipt': ['Receipts From Customers', 'receipts | collections'],
  '#rep:receivables': ['Receivables & Ageing', 'outstanding | what customers owe'],
  'bankrec': ['Bank Reconciliation', 'BRS | bank statement'],
  '#rep:tally': ['Bills Pending Issue', ''],
  'letters': ['Letters', 'Letter Register'],
  'letterhead': ['Letterhead', 'signatory'],
  'dashboard': ['Business Overview', 'Dashboard | Overview'],
  'analytics': ['Analytics', 'charts'],
  'approvals': ['Approvals', ''],
  'handoffs': ['Site Requests', 'Atlas requests | handoffs'],
  '#rep:exceptions': ['Open Exceptions', ''],
  '#rep:exceptions_month': ['Monthly Exceptions Review', ''],
  '#rep:unlinked': ['Documents Without a Customer or Vendor', 'Documents Not Linked'],
  '#rep:no_project': ['Documents Without a Project', 'Documents Not Linked to a Project'],
  '#rep:order_book': ['Order Book', ''],
  '#rep:order_lines': ['Order Line Status', ''],
  '#rep:order_margin': ['Sales vs Purchase Margin', 'Order Margin'],
  '#rep:order_profit': ['Planned vs Actual Margin', 'Order Profit'],
  '#rep:sales_people': ['Salesperson Summary', ''],
  '#rep:purchase_register': ['Vendor PO Report', 'Purchase Register'],
  '#rep:vendor_payments': ['Payments to Vendors Report', ''],
  '#rep:sales_register': ['GST Sales Register', 'GSTR-1'],
  '#rep:hsn_summary': ['HSN / SAC Summary', ''],
  '#rep:retention': ['Retention & Advance Ledger', ''],
  '#rep:payments': ['Receipts Report', 'Payments Report'],
  'masters:product': ['Products', 'Product List | items'],
  'hsn:search': ['HSN / SAC Search', ''],
  'hsn:master': ['HSN Rules', 'Team HSN Rules | HSN Master'],
  'settings:company': ['Company & Branding', 'Companies | Entity | logo | bank'],
  'settings:series': ['Document Numbering', 'Number Series'],
  'settings:defaults': ['Documents & PDF Defaults', 'columns | fonts'],
  'settings:terms': ['Terms Templates', ''],
  'settings:rules': ['Rules & Limits', 'Purchase & Billing | approval limits | period close'],
  'settings:users': ['Users & Access', 'roles | PIN'],
  'settings:modules': ['Modules', 'switch on | switch off | enable | disable'],
  'settings:controls': ['Controls & Audit', 'access review | exports log'],
  'settings:folder': ['Shared Folder', 'the office network | sync'],
  'settings:backup': ['Backup & Restore', ''],
  'settings:atlas': ['Atlas Link', ''],
};
/* an open document belongs to a page: that page stays marked in the sidebar and gives the heading its name (v5.2.5: by
   name, not by position, so adding a page can never point a document at the wrong one) */
const PAGE_PARENT = { orderview: 'orders', 'editor:quote': 'register', 'editor:so': 'orders', 'editor:vq': 'vqs', 'editor:po': 'pos', vbedit: 'vbills', vpedit: 'vpays',
  dcedit: 'dcs', miredit: 'mirs', grnedit: 'grns', dnedit: 'dns', project: 'projects', letteredit: 'letters' };
const BILL_PAGE = { pi: 'proforma', inv: 'invoice', cn: 'credit_note', ra: 'ra_bill', rc: 'receipt' };
function pageParent(t) {
  if (t !== 'billedit') return PAGE_PARENT[t] || t;
  const v = S.view === 'editor' || S.view === 'raedit' || S.view === 'rcedit' ? S.view : (typeof BL !== 'undefined' && BL.lastEditor) || 'editor';
  return 'bills:' + (v === 'raedit' ? 'ra_bill' : v === 'rcedit' ? 'receipt' : BILL_PAGE[S.kind] || 'invoice');
}
const pageAlias = t => (PAGE_NAMES[t] || ['', ''])[1];
/* how well a page answers what was typed: 4 its name, 3 one of its older names, 2 in its name, 1 in an older name, 0.5 where it sits */
function pageScore(q, t, label) {
  const has = txt => q.split(/\s+/).every(w => txt.toLowerCase().includes(w)), old = pageAlias(t).split(' | ').filter(Boolean);
  return label.toLowerCase() === q ? 4 : old.some(a => a.toLowerCase() === q) ? 3 : has(label) ? 2 : old.some(has) ? 1 : has(`${pagePlace(t)} ${label}`) ? 0.5 : 0;
}
/* where a page sits in the sidebar: "Purchase › POs & goods received" */
function pagePlace(t) {
  if (V5_DESK_PAGES.includes(t)) return 'Home';
  for (const m of NAV3) { const g = (V5_TREE[m.g] || []).find(x => x[2].includes(t)); if (g) return g[0] ? `${m.name} › ${g[0]}` : m.name; }
  return '';
}
(() => {
  NAV3.forEach(m => m.cats.forEach(c => c.pages.forEach(p => { if (PAGE_NAMES[p[1]]) p[0] = PAGE_NAMES[p[1]][0]; })));
  Object.values(GROUPS).forEach(g => g.forEach(p => { if (PAGE_NAMES[p[0]]) p[1] = PAGE_NAMES[p[0]][0]; }));
  HOME_MODULES.forEach(m => (m.links || []).forEach(p => { if (PAGE_NAMES[p[1]]) p[0] = PAGE_NAMES[p[1]][0]; }));
  document.querySelectorAll('.settabs [data-st]').forEach(b => { const n = PAGE_NAMES['settings:' + b.dataset.st]; if (n) b.textContent = n[0]; });
})();

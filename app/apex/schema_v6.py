"""Layout 6: the chart of accounts checked against Schedule III, the Income-tax Act 2025 and GST as they stood in December 2026. Shipped with Apex 1.0.0, so it is never edited again.

  * Accounts that a new company needs and that were missing. No account is removed and no code changes, so what is posted stays as it is.
  * Deposits move to Other Non-Current Assets, where Schedule III has wanted them since 2021.
  * A vendor keeps its tax details here: Udyam class, TDS, and GST under reverse charge."""

B, S, SITE, LINE_ = "Balance sheet", "Shared costs", "Site costs", "Line overheads"
NEW = [
    (1071, "Share Application Money", "Equity", "company", "Share Application Money", B, "Cr", "Money taken for shares not yet allotted. Allot within 60 days, or pay it back"),
    (1122, "Customer Advances, Over 1 Year", "Liability", "line", "Other Long-Term Liabilities", B, "Cr", "Year end: the part of 1401 that will be recovered after 12 months"),
    (1132, "Provision for Leave Encashment", "Liability", "company", "Long-Term Provisions", B, "Cr", "Year end, under AS 15"),
    (1203, "Loans from Directors, Payable on Demand", "Liability", "company", "Short-Term Borrowings", B, "Cr", "With no agreed date to pay back"),
    (1426, "TDS Payable: Commission", "Liability", "company", "Other Current Liabilities", B, "Cr", ""),
    (1427, "TDS Payable: Interest", "Liability", "company", "Other Current Liabilities", B, "Cr", "Interest on directors’ and other loans, not on bank loans"),
    (1428, "TDS Payable: Goods Bought", "Liability", "company", "Other Current Liabilities", B, "Cr", "Only when last year’s turnover was over ₹10 crore"),
    (1438, "Interest Payable to Micro and Small Vendors", "Liability", "company", "Other Current Liabilities", B, "Cr", "For paying late. The law wants it shown in the notes"),
    (1439, "Building Workers’ Cess Payable", "Liability", "company", "Other Current Liabilities", B, "Cr", "Where the company pays it, not the customer"),
    (1440, "Labour Welfare Fund Payable", "Liability", "company", "Other Current Liabilities", B, "Cr", ""),
    (1441, "Interest Accrued on Loans", "Liability", "company", "Other Current Liabilities", B, "Cr", ""),
    (1442, "Payable for Assets Bought", "Liability", "company", "Other Current Liabilities", B, "Cr", "Year end: vendors of office assets, kept apart from trade payables"),
    (1505, "Provision for Gratuity and Leave, Within 1 Year", "Liability", "company", "Short-Term Provisions", B, "Cr", "The part likely to be paid in the next 12 months"),
    (2006, "Office Fit-Out", "Asset", "company", "Property, Plant and Equipment", B, "Dr", "Work on a rented office, written off over the lease"),
    (2071, "Capital Work in Progress", "Asset", "company", "Capital Work in Progress", B, "Dr", "Assets being built or fitted, not yet in use"),
    (2122, "Advances for Assets", "Asset", "company", "Long-Term Loans and Advances", B, "Dr", "Paid ahead for computers, vehicles or fit-out"),
    (2204, "Goods for Resale", "Asset", "line", "Inventories", B, "Dr", "Bought for supply-only orders and not yet delivered. Partner of 4011"),
    (2406, "Margin Money with Banks", "Asset", "company", "Cash and Bank Balances", B, "Dr", "Held against guarantees, up to 1 year. The law wants it shown apart"),
    (2520, "GST Credit Reversed, to Take Again", "Asset", "company", "Short-Term Loans and Advances", B, "Dr", "Such as bills unpaid for 180 days. Match with the reclaim statement on the GST portal"),
    (2521, "Income Tax TCS Receivable", "Asset", "company", "Short-Term Loans and Advances", B, "Dr", "Match with Form 168"),
    (2522, "Income Tax Refund Due", "Asset", "company", "Short-Term Loans and Advances", B, "Dr", "After the return is filed"),
    (3205, "Interest on Income Tax Refund", "Income", "company", "Other Income", "Other income", "Cr", ""),
    (3206, "Old Balances Written Back", "Income", "company", "Other Income", "Other income", "Cr", "Amounts we no longer owe"),
    (4011, "Change in Goods for Resale", "Expense", "line", "Changes in Inventories", "Materials", "Dr", "Partner of 2204"),
    (4131, "Site Safety and Labour Welfare", "Expense", "line", "Other Expenses", SITE, "Dr", ""),
    (5123, "Loss on Sale of Assets", "Expense", "company", "Other Expenses", S, "Dr", ""),
    (5124, "Fines and Penalties", "Expense", "company", "Other Expenses", S, "Dr", "For breaking a law. Not allowed for income tax"),
    (5125, "Donations", "Expense", "company", "Other Expenses", S, "Dr", ""),
    (5126, "Commission and Brokerage", "Expense", "either", "Other Expenses", S, "Dr", "TDS applies"),
    (5127, "Exchange Difference", "Expense", "company", "Other Expenses", S, "Dr", "On purchases in a foreign currency"),
    (5128, "Doubtful Debts Provided For", "Expense", "line", "Other Expenses", LINE_, "Dr", "Partner of 2303"),
    (6004, "Interest on Income Tax", "Expense", "company", "Finance Costs", S, "Dr", "Late or short advance tax. Not allowed for income tax"),
    (6005, "Interest to Micro and Small Vendors", "Expense", "company", "Finance Costs", S, "Dr", "Not allowed for income tax. Partner of 1438"),
]
# code: (name as shipped, new name)
NAMES = {2121: ("Rent and Utility Deposits", "Security Deposits: Rent and Utilities"), 3202: ("Discounts Received", "Cash Discounts Received"), 5005: ("Bonus and Gratuity", "Bonus, Gratuity and Leave"),
         5119: ("Interest and Late Fees on Taxes", "Interest and Late Fees: GST and TDS")}
HEADS = {2121: "Other Non-Current Assets", 6003: "Other Expenses"}
NOTES = {
    1111: "With an agreed date to pay back after 12 months. The director signs a declaration that it is not borrowed money",
    1131: "Year end, under AS 15. The part due within 12 months goes to 1505",
    1202: "Year end: the next 12 months’ instalments of 1101 and 1102",
    1301: "The Udyam class under Vendor Tax Details decides this. The law wants it shown separately",
    1414: "Set the rate under Vendor Tax Details, and Apex posts it with the bill. Paid in cash, not from credit",
    1421: "Pay by the 7th of the next month, and by 30 April for March",
    1504: "In the balance sheet this is shown less 2517, 2518 and 2521",
    2071: "Assets being built or fitted, not yet in use",
    2121: "Shown as security deposits under Schedule III",
    2517: "Match with Form 168, which was Form 26AS up to March 2026",
    3002: "No installation in the order. Partner of 4010",
    3202: "For paying a vendor early. A discount on the bill itself lowers the purchase",
    5113: "Annual filings with the Registrar",
    5118: "Blocked credits, such as food and cars",
    5121: "Written off now under AS 26. Income tax allows it over 5 years",
    6003: "For bids, performance and advance guarantees. Follows the project it was given for",
}


def q(v):
    return "'" + str(v).replace("'", "''") + "'" if isinstance(v, str) else str(v)


_SQL = "\n".join(
    [f"INSERT INTO accounts (code, name, type, split, head, grp, side, note) SELECT {c}, {q(n)} || CASE WHEN EXISTS (SELECT 1 FROM accounts WHERE name = {q(n)}) THEN ' ({c})' ELSE '' END, {', '.join(map(q, rest))};" for c, n, *rest in NEW]      # noqa: S608 - fixed words
    + [f"UPDATE accounts SET name = {q(new)} WHERE code = {c} AND name = {q(old)} AND NOT EXISTS (SELECT 1 FROM accounts WHERE name = {q(new)});" for c, (old, new) in NAMES.items()]  # noqa: S608 - fixed words
    + [f"UPDATE accounts SET head = {q(h)} WHERE code = {c};" for c, h in HEADS.items()]      # noqa: S608 - fixed words
    + [f"UPDATE accounts SET note = {q(t)} WHERE code = {c};" for c, t in NOTES.items()])      # noqa: S608 - fixed words
V6 = _SQL + """
ALTER TABLE vendors ADD COLUMN rcm_pct TEXT NOT NULL DEFAULT '';
ALTER TABLE vendors ADD COLUMN tax_at TEXT NOT NULL DEFAULT '';
UPDATE vendors SET tax_at = created_at WHERE ext = '';
"""

# The independent review of 1.0.3, point by point (Apex 1.0.4)

63 numbered points: 61 fixed, 1 fixed in part (M9), and 1 where no fault was found (H21). Below them are the small points. The tests are in `tests/test_review_103.py`, `tests/test_review_103_money.py`, `tests/test_map.py` and `tests/test_gate.py`.

| Point | Result | What was done | Own test |
|---|---|---|---|
| C1 | Fixed | A chart keeps its words in the program and writes them as text. Nothing is read back from the page as HTML. | Yes |
| C2 | Fixed | Under reverse charge the vendor charged no GST, so only the price comes off what we owe. The entry always balances. | Yes |
| C3 | Fixed | A bill with an issued debit note, or whose GST credit is taken, cannot be cancelled. When a bill is corrected, its debit notes are worked out again, so their GST comes off once. A debit note cannot be cancelled after the credit was taken. | Yes |
| C4 | Fixed | A debit note first lowers what is still to pay. The rest becomes an advance with the vendor. | Yes |
| H1 | Fixed | The window follows a message only from Apex's own address, only in the expected form, and asks for the network rule only on the main PC. The check on real WebView2 is part of BUILD-TEST.bat. | Yes |
| H2 | Fixed | What a screen leaves out stays as it is, and approval limits are always taken from the records unless the Owner saves. Yes and 1 are not the same any more. | Yes |
| H3 | Fixed | An issued PO, a closed or cancelled order and a quotation that is not a draft keep their lines, prices, party, GSTIN and date. Notes can change. | Yes |
| H4 | Fixed | A link is ended only by the thread that carries it. | Yes |
| H5 | Fixed | The PC is looked up again at the moment its pages open, and a removed PC is remembered at once. | Yes |
| H6 | Fixed | A greeting has 10 seconds in all and is read in blocks. Every open link counts against the limit. The join code is looked at again when it is used. | Yes |
| H7 | Fixed | An answer is followed to its end by its length, so a slow PDF comes whole. The advice as written used up all connections in the twelve-PC test. | Yes |
| H8 | Fixed | Links to other places are skipped, every path is checked, and part files are removed. Papers beside a backup come back only from Apex's own second copy, or when the person ticks the box. | Yes |
| H9 | Fixed | The records are held while a backup is put back, one at a time, and after a failure they open again and are watched again. | Yes |
| H10 | Fixed | The records hold a fingerprint of each sign-in. Copies hold no sign-ins and no join code. The keys of joined PCs stay in the copy on purpose: without them every PC would have to join again after a restore. | Yes |
| H11 | Fixed | Sales without an order, and cancelled projects, are left out of the month-end comparison. | Yes |
| H12 | Fixed | Advances count by day and only this year's. Older advances are used up first. | Yes |
| H13 | Fixed | A percent typed with its sign means what it says. | Yes |
| H14 | Fixed | Only posted bills count, for credit notes too. | Yes |
| H15 | Fixed | The vendor's own TDS kind is used. | Yes |
| H16 | Fixed | A credit note for a rate does not lower the quantity that is billed. | Yes |
| H17 | Fixed | A return cannot be taken back once the replacement has come. | Yes |
| H18 | Fixed | The bill waits until its PO is copied, and is tried again. | Yes |
| H19 | Fixed | Bank matches in a closed month stay. | Yes |
| H20 | Fixed | The receipt voucher counts the bills of the period that used the advance. | Yes |
| H21 | No fault found | The share and the amount are kept in two values with similar names (deliv and delv), so the ring shows rupees. A test now makes sure. | Yes |
| H22 | Fixed | Each of these steps holds its lock and saves only if nobody saved in between. | Yes |
| H23 | Fixed | The order goes back to what it was when the step after it fails. A discount of 100% or more is refused. | Yes |
| H24 | Fixed | A refund from a vendor is entered under Accounts, Vendor Tax Details. Records from before 0.4 that wait for a decision can be decided. | Yes |
| H25 | Fixed | PDF columns, page size, deep letters, money without a figure, numbering with a damaged file, and the lock file are all fixed as advised. | Yes |
| M1 | Fixed | The old window is closed after the change is saved. While testing this, a bigger fault was found: a new role counted only after somebody opened the dashboard. The role now comes from Apex's own records with every call. | Yes |
| M2 | Fixed | Each asks for the right of its own document. Measures show only what the role may see. The marks are taken under a lock. | Yes |
| M3 | Fixed | All four. A person who may only look gets a PDF of their own; the office's copy is not touched. | Yes |
| M4 | Fixed | One rule for a file name, used everywhere. | Yes |
| M5 | Fixed | The join code ends when an Owner or Admin is switched off or loses the role. | Yes |
| M6 | Fixed | The rule is for Private and company networks. It is now read where Windows keeps it, which is the same in every language. If it cannot be read, the answer is no. Needs a try on a real PC. | Yes, without Windows |
| M7 | Fixed | Network addresses, Windows folders, a whole system disk and Apex's own folder are refused. A shared folder is used through a drive letter. | Yes |
| M8 | Fixed | If the record keeper does not close, this PC stays the main PC and goes on starting with Windows. | Yes |
| M9 | Fixed in part | The total unpacked size is limited to 4 GB. Saving is not stopped during a copy: the documents are read after the records, and any difference is put right by the check at the next start, which is tested. | Partly |
| M10 | Fixed | Checked before anything is written. | Yes |
| M11 | Fixed | Links are left out and named in the report. | Yes |
| M12 | Fixed | Written privately from the first byte. On Windows the files take the rights of the person's own folder. | Yes |
| M13 | Fixed | Locked, and only the oldest names are let go. | Yes |
| M14 | Fixed | Same checks as Apex. The referrer rule is same-origin, because with no-referrer the browser hides where a form came from and the new check would refuse Apex itself. | Yes |
| M15 | Fixed | The words after a table stay. | Yes |
| M16 | Fixed | Spaces and marks that cannot be seen are passed over first. | Yes |
| M17 | Fixed | All three. | General tests |
| M18 | Fixed | The discount on the whole order counts, and both reports treat debit notes in one way. | Yes |
| M19 | Fixed | State codes are part of what is approved. Something approved before may be asked for once more. | Yes |
| M20 | Fixed | A blank name is nobody. Debit notes after the chosen day do not count. | Yes |
| M21 | Fixed | 9, 09 and a space before it are one state. | Yes |
| M22 | Fixed | The same serial twice on one paper is refused. | Yes |
| M23 | Fixed | One rule for the order of copies. | Yes |
| M24 | Fixed | The file is unpacked once with a limit. A lone 0.25, 0.5 or 0.75 is read as that many percent, not as a share. | Yes |
| M25 | Fixed | The planned days and the days left are kept apart. | Yes |
| M26 | Fixed | Signs, paise, times and long words. A bank that puts a minus on every withdrawal is noticed. | Yes |
| M27 | Fixed | 100000.0 is kept as 100000. | Yes |
| M28 | Fixed | Unknown states, lines and a missing invoice print. A QR code that is too long is refused when it is read in. | Yes |
| M29 | Fixed | Such words are left out of the links. | Yes |
| M30 | Fixed | All seven. A numbered proforma is cancelled, not deleted. | Yes |
| M31 | Fixed | All eight. | General tests |
| M32 | Fixed | Whether the GST credit came first is part of what is compared. Changing reverse charge now says how many bills keep the old one. The older bills are locked fully in layout 7. | Yes |
| M33 | Fixed | The growing of the panels is taken out before measuring. | Yes |
| M34 | Fixed | The opening is set only for the dashboard, and any other page clears it. | Yes |

## Small points

| What | Result | Note |
|---|---|---|
| Networking, host, backup | Fixed | All points. For `on_done` nothing had to change: WebView2 reports frames separately, so a frame cannot reach it. |
| Sign-in token before signing in | Fixed another way | A form from another site is refused by its Origin and Sec-Fetch-Site headers, and the cookie is SameSite. |
| Tax, calculation, core | Fixed | All points except the next one. |
| Vendor Tax Details asks for TDS vendor by vendor | Left for later | It is at most 50 vendors a page and takes well under a second. Joining it into one question would change the TDS rules just corrected. |
| Pages, dashboard, sign-in | Fixed | All points, among them: the twelfth room, no moving picture on the waiting pages, a click goes straight in, whole rupees below nothing, plurals. |
| Modules from Compass | Fixed | All points that name a fault, and the lines without a description where one was found: cancelled receipts keep their day, a copied letter starts clean, a draft PO is not amended, a tender's history starts with its first status. |
| One copy of the rules | Fixed | `trade/core/{calc,importer,textclean}.py` now lead to `apex/rules/`. A test makes sure they are the same. |

## To try on a real Windows PC

1. The title bar buttons and pulling the top edge (H1). `BUILD-TEST.bat` checks the part they need.
2. Let Other PCs In, on a network that Windows calls Private (M6).
3. Bringing back a backup from Apex Setup (H9).

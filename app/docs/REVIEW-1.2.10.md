# Two reviews of Apex 1.2.9 combined, and what 1.2.10 corrects

28-Dec-2026. The first review (R) ran 1.2.9 and compared it with 1.2.7 and with the 1.2.8 that was missing from it. The second (M, and the sections on speed and robustness) is an outside review of the code. Each point of the second was checked against the running program with made-up records. The records of the Company were not available and were not used.

## Result

| Verdict | Points |
|---|---|
| Fault, corrected | R-01 to R-14, M-01, M-02, M-03 |
| Not a fault | M-04, M-05, M-06 |
| Improvement, made | The two new lists in `READS` |
| Improvement, not made, with the reason | Database queries, unused picture part, compressed pages, splitting large files, new test tools |
| Already there | Check of every backup, upgrade test from older layouts, random use with rules that must hold |
| For the Owner to decide | Signing, one database, a check of the backup shown on the System page, a diagnostics file |

The two reviews do not overlap: neither had found what the other did. The layout of the records is not changed.

## Points of the first review

| No. | Correction |
|---|---|
| R-01 | `apex/link.py`, `apex/expected.py`, their tests and the build notes are taken from the missing 1.2.8 |
| R-02 | `esc()` in `pdfgen.py` looks at the font that is used, and takes a missing character from the next font that has it |
| R-03 | Address, GSTIN, state and place of supply on the Delivery Challan |
| R-04 | `split_lines()` in `measurement.py`: lines that are together not more than the sales order line add up. On one sheet, a second place goes on from the first |
| R-05 | `_not_inspected()` in `api/logistics.py` |
| R-06 | `left()` in `inspection.py` gives the quantity that no request covers. The list, the issue and the result all use it |
| R-07 | `Paper.fit()`, and the width of the RA Bill's columns is set from their totals |
| R-08 | The options of a letter are read through the same check as the letter |
| R-09 | The company of the letter comes first in the letterhead. The page keeps the offices it does not show |
| R-10 to R-13 | See the change log |
| R-14 | The test with recorded cases is not changed. New tests name what rule 46 and rule 55 ask for |

**A limit of R-04.** A work order for fixing half of a line and finishing the same half looks like two places, because the two are together not more than the line. The quantities then add up. In that case, link only one of the two to the sales order line.

## Points of the second review

### M-01: material accepted twice when a result is corrected. Right, corrected
Tried: request 1 rejected, request 2 issued for the same goods, then request 1 corrected to Accepted. Both counted. Now the quantity is checked when a result is entered too.

### M-02: "Accepted with comments" with every item rejected. Right, corrected

### M-03: print options brought back by an open page. Right, corrected for all documents
The review names the inspection request. The same happened with every kind of document, as the version does not change with the options. The correction is in `save_doc()` in `storage.py`, once for all.

### M-04: a logo with no width or height. Cannot happen
PNG, GIF and BMP files with a width or height of 0 were tried. The picture library refuses each, and Apex then prints the company's name. The upload refuses them too.

### M-05: `measured()` relies on recorded measurements only. Not a fault
It has one caller, which passes only recorded ones. This is now said in its description.

### M-06: `grid()` needs a description column. Not a fault
All tables have one. A table without it would fail in its first test, with a clear error.

## Speed

Measured on the five years of data in `tests/test_speed.py`, or on made-up trade documents.

| Point | Measured | Decision |
|---|---|---|
| Queries in loops, Home page | 0.07 s for the Owner. The limit is 1 s | Not changed. The gain would not be noticed, and the code would be harder to check |
| Queries in loops, GST report and forecast | 0.02 s and 0.3 s. The limit is 5 s | Not changed |
| Posting to the accounts at start | 1,336 documents: 0.9 s for the first start, 0.03 s to look for changes | Not changed. A gain of 3 to 5 times would be a part of a second, once a day |
| `list_mirs` and `challans_to_inspect` in `READS` | Both only read | Made |
| Leave out `PIL/_avif` | Saves about 8 MB on the disk | Not made. A site photo in this format that is named .jpg is taken today, and would be refused |
| Compressed page files for other PCs | 1.1 MB would become 0.36 MB. Kept by each PC for a day | Not made now. On an office network the gain is about a tenth of a second a day. Worth it if a PC joins over a slow link |

## Robustness

- **Splitting large files.** No fault comes from their size, and a large move of code can bring new ones. To be done part by part, when a file is changed anyway.
- **`hypothesis` and `mypy`.** Both are new dependencies. `tests/test_simulation.py` already runs 60 days of random use, four times, and checks rules that must hold. To be decided by the Owner.
- **Check of backups.** `backup.make()` opens each copy and runs `integrity_check` before it is kept, and restoring is tested. A weekly trial restore with its result on the System page would add the check of the seal.
- **Upgrade tests.** They are there for the databases of 0.1.0, 0.2.0 and 0.3.0. Every step from 1 to 14 was also compared with a new database for this version.
- **Test of the Windows program.** `build_windows.py` tests the finished program before it zips it. An automatic Windows build needs a place to run.
- **Signing, one database, `payee` and `bill_no` in columns.** For a later version. They change the layout of the records or need a certificate.
- **Encrypted backups.** The Owner decided on 28-Dec-2026 not to do this.

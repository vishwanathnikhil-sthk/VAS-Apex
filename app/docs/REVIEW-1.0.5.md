# The follow-up review of 1.0.5, point by point

Every point has a test in `tests/test_review_105.py`.

| Point | Level | Result | What was done |
|---|---|---|---|
| R1 | Critical | Fixed | Whether ITC was availed less a note is now stored on the note itself. Affected records are corrected at the update, in open months |
| R2 | High | Fixed | Caused by the renaming in 1.0.5. The list asks for the new name, and a test now checks the filters of every list |
| R3 | High | Partly a fault | The 404 and the error between drives C: and D: do not occur in Apex: the preview folder is set inside the records folder (`trade/host.py`, `Trade.__init__`). The order of the steps was changed as advised, for safety, and a test opens the file as a view-only user |
| R4 | High | Fixed | Both steps take the same lock, always in the same order, and the note is saved only if nobody changed it |
| R5 | High | Fixed | Uses the stored mark of R1 |
| R6 | High | Fixed | A cancelled advance and its reversal are left out. On a day between the two, the advance still counts |
| R7 | Medium | Fixed | Debit notes after the chosen day are left out |
| R8 | Medium | Fixed | Only issued bills count in the GST report, and refunds count from their own day. A draft still reserves its advance, so that it is not used on two bills |
| R9 | Medium | Fixed | The step is refused with a message |
| R10 | Medium | Fixed, one part no fault | The old mark is cleared and the address is checked. The movement was already stopped: `on = false` is the first step of `close()` |
| R11 | Medium | Fixed | The two labels, and the total of all notes on one bill |
| R12 | Low | Fixed | A tender saved with the old word is read as Payable. All other stored words changed in 1.0.5 were checked: no other is affected |
| R13 | Low | Fixed | The answer is followed chunk by chunk, and the end time has a lock |
| R14 | Low | Fixed | Escaped |
| R15 | Low | Fixed | The sentence, and one rule for vendor names |

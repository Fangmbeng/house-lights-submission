# Independent defect checks

The unmodified control passed all 1,549 checks. Each patch applies separately with `patch -p1` from a fresh private task root. Run the resulting reference through the offline verifier. The expected score and exact lost checks for each patch are in `expectations.json`. The corresponding captured result is in `verifications/<name>/1/`. All checks outside the named failures passed.

| Patch | Single change | Failed checks | Score |
|---|---|---:|---:|
| fixed-cutoff | Assumes 11 pm even on a night with an earlier close. | 5 | 99.80 |
| reserve-penny | Discards one cent when a venue also carries a reserve. | 1 | 99.96 |
| oversized-workspace | Allocates 16 KiB per accepted transaction, exhausting address space on both busy nights. | 34 | 97.00 |
| narrow-count | Truncates vote counts to an unsigned 64-bit field. | 11 | 99.79 |
| unsigned-reserve | Turns reserve reductions into increases. | 18 | 98.58 |
| weighted-histories | Substitutes total votes for the number of distinct histories. | 13 | 99.26 |
| window-order | Sorts bank discrepancy values in increasing order. | 10 | 99.70 |
| return-order | Sorts return pairs by name instead of original payment date. | 4 | 96.40 |
| discard-closed-votes | Reports distinct histories in place of the prior date’s weighted vote total. | 13 | 99.84 |

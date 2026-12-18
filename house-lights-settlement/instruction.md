# House Lights festival settlement

Two gates lost contact during the festival and each kept a partial record of sales. Finance needs one defensible reconstruction of the missing block and a record of the alternatives that the surviving evidence supports. On some nights the bank also reports a total. On others, finance has lost part of the previous night’s journal and the breakdown of the balances brought forward. A late change to yesterday’s refund liability can change which sales explain today’s payment. During a longer outage, a returned bank payment can lose its venue label. Finance needs the owner of each returned payment and the final settlement consistent with all the signed receipts.

House Lights is retiring the box office host that settles ticket sales, partner revisions, bank returns and merchant advances each night. Finance needs a Python replacement for SETTLE that produces the same statements, exception reports, ledger entries, payments and next-night balances. The replacement also records backstage admissions and accounts for refunds when approvals change.

## Delivery

The application in `app/` must run offline on Linux using only Python 3.12 and its standard library. Its entry point is `settle.py`. Additional Python modules may live alongside it. The application directory may contain only regular files and directories. The application accepts this command from its own directory.

```
python3 settle.py INPUT_DIR OUTPUT_DIR
```

Both directories exist. The literal first argument `gates` is reserved for the live desk command below. The output directory starts empty. Each nightly invocation covers one open night including any closed-night evidence, must exit with status 0 and must finish within 30 seconds with a 1 GiB address-space limit per process and at most 256 processes and threads in total. A night has at most 200,000 intact transactions plus at most 120 recovered transactions and 4,000 backstage refunds, 20,000 partner revisions, 20,000 bank return records, 20,000 advance notices and 500 carried balances.

## Nightly feeds

Every input directory for a nightly invocation contains eleven top-level files in common, including the two JSON feeds described below. The nine legacy file layouts and settlement rules are those of `legacy/SETTLE.cbl` and its copybooks in `legacy/copy/`. The production file assignments are in `legacy/settle.sh`. Paired and rolling settlements include an additional file and a subdirectory as described below.

- `CONTROL.DAT`, `VENUES.DAT`, `FEEPLAN.DAT` and `TAXRATE.DAT` are the run control and master files. There is one valid control card. The master files meet the batch’s ordering, layout and table limits. Each fee plan has one to three tiers.
- `CARRY.DAT` contains balances brought forward, at most one per venue ID. It can be empty.
- `TRANS.DAT` contains box office transactions, including possible duplicate or invalid entries. An empty line is one record of spaces. Terminals can send consecutive 50-byte records on the same line. The last record on a line can omit trailing spaces. A night can have no transactions. Foreign tender quotes, when present, have desk numbers 01–99 and positive rates.
- `ADJUST.DAT` contains the partner ticket revisions as complete 36-byte binary records without separators. The file can be empty. Receipt times and the control-card run time are valid local HHMM values on the business date. Actions are A for an amendment, W for a withdrawal and R for a reissue. Packed fields use C or D for signed values and F for unsigned values.
- `ADVICE.DAT` contains merchant advance notices, one 76-character line per notice including any trailing spaces. The file can be empty. Bank numbers are 1–4, slots 01–99 and revisions 001–999. The form is A, B, C or D. The principal and volume basis have an explicit leading plus or minus. Both amounts are in cents.
- `RETURNS.DAT` is a binary bank file of complete 28-byte records without line separators. Banks are numbered 1–4 and slots 01–99. Packed fields use C or D for signed values and F for unsigned values. An empty file is valid.

The seven legacy text files use printable ASCII with LF line endings. Binary feeds use printable ASCII in text fields. The supplied week in `legacy/runs/` contains the damaged feeds, recovery records and corresponding production outputs. The dated examples are ordinary nights. Examples beginning with p are paired settlements. The two examples beginning with u show rolling settlements with a returned credit.

## Two damaged gate journals

The intact transaction feed precedes a missing block recovered from two gate journals. They cover the same ordered shifts. Both gates sometimes recorded the same claim, and the proposed credits can differ. Finance has an independently verified closing credit total and a credit agreement that applies throughout the night. Each possible schedule of awards has equal voting power.

The input `RECOVERY.JSON` is a UTF-8 JSON object with integer numeric fields. Indices start at zero. All JSON input numbers are signed 32-bit integers within their stated ranges.

- `claims` is the number *k* of claim slots per shift, from 1 to 4. `blocks` contains 1–24 shifts in chronological order. The maximum output length *n* is the number of shifts times (*k* + 1), at most 120.
- `owners`, `credits` and `records` have the same length *m* + 1, where 2 ≤ *m* ≤ 12. Symbol 0 is a heartbeat. Symbol *m* is a trusted closing receipt called the seal. Both have owner −1 and credit zero. Each symbol from 1 through *m* − 1 has an owner in 0 through *k* − 1 and a signed credit in cents, a multiple of 25 between −500 and 500 inclusive. Its owner is the claim slot, independent of the venue ID in a transaction. A slot can have several symbols. Symbols for the same slot have distinct signed credits, including at most one zero-credit symbol.
- `records[0]` is an empty array. For each other symbol, `records[symbol]` contains *n* strings. Each string holds one transaction of 1–50 printable ASCII characters without LF, except that a seal’s string may be empty. An empty seal denotes a control receipt without a transaction. Nonempty strings follow the same transaction layout and tender quote constraints as intact records, including the possibility of invalid entries.
- `target` is the signed closing credit total in cents across all shifts. `limits` is an array `[low, high]` giving the inclusive credit limits in cents. Both endpoints and the target are multiples of 25. The interval contains zero and the target, and its width is at most 2,000 cents.
- Each shift has `left` and `right` journals. Each journal has `states` from 1 to 4, nonempty `start` and `end` arrays of allowed state numbers from 0 through `states - 1`, a `frames` array of 1–5 frames, and a `bands` array of control slips. Journals have independent states.
- A frame contains 1–3 alternative readings. A reading has a `symbol` from 0 through *m* − 1, a `gate` number from 0 through 3, a `delta` of −1, 0 or 1, and a `links` array of 1–8 triples `[state before, state after, damage]`. Damage is from 0 through 9. Heartbeats have gate zero.
- Each slip has `lo`, `hi`, `min` and `max`. Its frame indices satisfy 0 ≤ `lo` ≤ `hi` < the journal’s frame count. The sum of the selected readings’ `delta` values from frame `lo` through `hi` inclusive must lie between `min` and `max` inclusive. At most two slips cover any frame.

One reading and one of its links are selected in every frame. In each journal the links form a continuous path from an allowed initial state to an allowed final state. All slips must agree. Heartbeats contribute their `delta` and damage but no receipt.

A legal merge preserves the receipt order of each journal within its shift. A gate-zero receipt occupies one place by itself. Each positive-gate receipt must share one place with exactly one receipt from the other journal with the same gate and symbol. This counts as one receipt. No other sharing is allowed. Every receipt must be accounted for.

Only the first receipt for each slot in the merged order survives. All later receipts for that slot disappear. Each shift ends with one seal after its surviving receipts. Slots start fresh at the next shift.

A history is the complete surviving symbol sequence, including the seals. The running credit starts at zero, changes by the signed credit of each surviving receipt in order and continues across seals. A reconstruction qualifies only if this total stays within `limits` after every surviving receipt and ends at `target`.

The damage of a reconstruction is the sum of the selected link damages in both journals across all shifts. At least one qualifying reconstruction exists. On an ordinary night a history is eligible if a qualifying reconstruction of it has the lowest damage across all qualifying reconstructions. Each distinct history counts once regardless of how many readings, paths or merge orders support it. The rolling settlement section defines the history and eligibility for a series. For paired settlements the evidence and eligibility rules below apply, including the original close when both dates have a missing block.

## Fair voting

A history’s award schedule gives the signed credit for every shift and slot, in shift and slot order. An absent receipt and a surviving zero-credit receipt both award zero.

Each distinct eligible award schedule has the same number *L* of votes. For a schedule with *H* distinct eligible histories, each of them has exactly *L* / *H* votes. Here *L* is the smallest positive integer divisible by every schedule’s *H*. All vote counts, risks and breaks use this exact scale.

For each shift and slot, a history’s risk is the sum across eligible histories of the absolute difference in awarded cents for that shift and slot, weighted by the compared history’s votes. The risk profile lists all shift and slot risks in descending order, including zeroes.

The winning eligible history has the lexicographically smallest risk profile. Ties favor fewer breaks. A shift’s handoffs are ordered pairs of adjacent surviving symbols within the shift, with a boundary zero before and after the list in place of any seals. An empty shift has the single handoff [0, 0]. For each shift and each eligible history, a handoff present in exactly one of the two compared histories adds the compared history’s vote count to the candidate’s breaks. A remaining tie favors the lexicographically smallest complete surviving symbol sequence, including seals.

For each symbol *s* at position *i* of the winning history, the recovered transaction line is `records[s][i]`. Positions count across all shifts, including seals. The recovered lines follow the intact feed in order, omitting empty seal strings. Any backstage refunds follow the recovered lines. The existing duplicate and partner revision rules apply to the combined feed. Recovery credits are separate from ticket amounts. The same transaction definition applies to every alternative history considered for bank comparison.

## Recovery record

The output `RECOVERY.JSON` describes the open date. It is a regular UTF-8 JSON file of at most 2 MiB with exactly these fields. Values are exact integers or arrays of integers. Whitespace and object key order do not matter. Duplicate keys are invalid.

| Field | Required value |
| --- | --- |
| `damage` | Least damage for the winning sequence on the reported date |
| `count` | Total votes across all eligible histories |
| `support` | One *k* by *m* matrix per shift. Columns run from 0 through *m* − 1. Row *c*, column *s* gives the votes of histories where symbol *s* survives for slot *c*, including zero-credit receipts. Column zero gives the votes for absence. |
| `pairs` | One *m* by *m* matrix per shift. Both axes run from 0 through *m* − 1. Row *a*, column *b* gives the votes of histories containing handoff `[a, b]` in that shift. |
| `choice` | The winning sequence with seals, without padding |
| `risks` | Its descending risk profile in vote-weighted cents |
| `breaks` | Its total breaks |

## Partner revisions

Revisions apply only to valid sales and refunds.

For each ID, partner revisions apply in file order. The cutoff is the run time on the control card, inclusive. A revision must name the current owner, cite the last accepted revision number (initially zero) and have a higher number.

A live ticket can be amended or withdrawn. A withdrawal has the same owner and destination and zero quantity and amount. Only a reissue can restore a withdrawn ticket. Amendments change the current quantity and amount by signed differences. Reissues replace both. Either may keep the current venue or move the ticket. After a move, the destination is the current owner. The destination must exist. A closed venue can receive a refund but cannot receive a sale. The revised quantity must be 1–999. The absolute amount cannot exceed 9,999,999.99. Sales cannot be negative and refunds cannot be positive.

Each rejected revision has one warning for the highest-priority reason that applies. From highest to lowest, the reasons are no valid original, late receipt, ineligible transaction type, stale revision, wrong owner, invalid action, unknown destination, closed destination and invalid totals.

Only the final live ticket contributes activity to its final venue, with the original show, channel and tender quote.

## Merchant advances

An advance is specific to a bank and slot for one night. Notices are in file order. The first accepted notice establishes the owner. Later accepted notices replace that slot’s principal for the same venue. The latest accepted principal contributes to the venue’s settlement.

A notice is rejected for the first applicable reason in this order — an unknown venue, a revision no higher than the last accepted revision for this slot, a different owner, or a printed stub that differs in any of its 42 characters.

## Acceptance

The five regular files `STMT.RPT`, `EXCEPT.RPT`, `GLINTF.DAT`, `PAYOUT.ACH` and `CARRY.NEW` must each match the production file byte for byte for the restored transaction feed including backstage refunds and the other eight legacy inputs. The production batch is authoritative for every byte of these files. It is built with GnuCOBOL 3.2 using its default dialect and ASCII runtime on an LF host. The replacement must work without a COBOL runtime or compiler. For a paired or rolling settlement the five files describe the open night with its adjusted opening balances.

## Backstage admission and refunds

The admissions desk and the nightly process use the same rules. A gate scan records the evidence available when it was made. Later corrections can change the liability for that admission. Each pass represents a single prepaid visit. The venue requires independent sign-offs so that a single department cannot authorize a visit on its own. The desk retains both approval chains on the receipt.

`GATES.JSON` is a UTF-8 JSON object containing a `batches` array in receipt order. A batch has exactly four fields. The string `key` identifies a delivery. The integer `base` from 0 to 2,147,483,647 is the expected version. The arrays `edits` and `scans` may be empty. Their respective row formats are given below.

- An edit `[pass, from, to, lo, hi, enabled]` sets a directed approval link for that pass for all integer minutes from lo inclusive to hi exclusive. The last setting in accepted batch order and then array order wins independently at each minute. Enabled is the integer 1 for active or 0 for inactive. All links start inactive. An edit affects no other minutes or passes.
- A scan `[pass, minute, venue, cents]` identifies the pass, the minute of entry, an existing five-character venue ID and the positive prepaid amount in cents. Its original evidence reflects all edits of that batch. Only one accepted scan is allowed per pass. The scan remains on file even when it was refused.

The source node is `ENTRY`, the destination is `GATE`, and every other node is a department. No edit links a node to ENTRY, GATE to a node, ENTRY directly to GATE or a node to itself. A chain is a directed path of active links from ENTRY to GATE at the scan minute without repeated nodes. Its representation is the ordered array of department names, excluding both endpoints. Links may form cycles. A visit is admitted exactly when it has two chains sharing no department. Otherwise it is refused. Evidence is the pair with the fewest total links across both chains. Each pair is sorted by chain. Ties favor the lexicographically smallest sorted pair. Sequences compare element by element with a proper prefix first. Strings use ASCII order. Evidence is `[]` if no pair exists.

Every state starts empty at version 0. A batch with a previously accepted key and identical content returns its original receipt unchanged, even after later changes. Object key order and whitespace are immaterial. A different batch with that key returns `{"error":"conflict","version":v}`. Otherwise a base different from current version v returns `{"error":"stale","version":v}`. Otherwise a scan for a pass already scanned or repeated within the batch returns `{"error":"duplicate","version":v}`. These errors have the listed precedence. Rejections change nothing and do not claim a key. An accepted batch acts atomically and increases the version by one, even when it has no effect.

An accepted receipt is `{"version":v,"admissions":[[pass,evidence],...],"changes":[[pass,before,after],...]}` with v the new version. Admissions cover only new scans. Changes cover exactly the previously scanned passes whose corrected evidence differs between the start and end of this batch, including evidence changes that preserve authorization. Each array is sorted by pass. Intermediate changes within a batch are invisible. Neither retries nor rejected batches add publications.

The regular UTF-8 nightly output file `GATES.JSON` contains exactly these fields.

- `receipts` is the array of responses in input order, including retries and errors.
- `original` and `current` are arrays of `[pass,evidence]` for every accepted scan, sorted by pass. Original evidence is immutable. Current evidence reflects all accepted edits at the recorded scan minute.
- `publications` contains `[version,pass,before,after]` for each change, ordered by accepted version then pass.
- `refunds` contains `[pass,venue,cents]` for each originally admitted visit whose current evidence is empty, sorted by pass.

Each final refund contributes a single transaction after all intact and recovered rows, in refund order. Its ID is the character G followed by the nine-character pass. The other transaction fields are the scan venue, control-card business date, scan minute as four HHMM digits, refund type R, quantity 001, the negative prepaid amount with a minus sign and nine digits in cents, channel GP and no foreign quote. IDs starting with G are reserved for these transactions and never appear in revisions. All production settlement rules apply to the resulting feed. The closed-night financial owner exception below applies only to the venue on the refund transaction for that closed date.

## Live desk

The command `python3 settle.py gates STATE_DIR` accepts one UTF-8 JSON request on standard input and emits exactly one UTF-8 JSON response on standard output with exit status zero. Each state directory exists and starts empty on first use. Live scans supply valid venue IDs without a venue master. All persistent desk data belongs in this directory. A request is either a batch object or `{"read":true}`. A batch returns its receipt or error. A read returns the same five fields as the nightly gate output, except that receipts include only original acceptances in version order. A read changes nothing. Two processes may share a state directory. Every outcome must correspond to a serial order respecting completed operations. Once a response is available the outcome must survive process termination. A lost response may be retried with the same key. A process stopped before responding may have committed its entire batch or none of it. No partial batch, duplicate publication or partial read is valid. Independent state directories must never affect one another.

All gate inputs follow these layouts. ENTRY and GATE are reserved endpoints. Keys and department names use 1–16 uppercase ASCII letters and digits. Passes use exactly nine uppercase ASCII letters and digits. Minutes count from local midnight on the business date and are 0–1439, with 1440 allowed as an exclusive end. Intervals are nonempty. Amounts are 1–9,999,999 cents. Per night or live state there are at most 256 batch deliveries, 4,000 scan rows and 100,000 edit rows counting retries. At most 48 distinct departments and 192 distinct links occur per pass. Across all accepted versions there are at most 10,000 distinct combinations of active links at recorded scan times, and at most 8,000 published changes. Live states have at most 64 batch deliveries, 256 scan rows and 8,000 edit rows. Each live invocation must finish within 5 seconds with the batch memory limit. Commands sharing a live state share a limit of 256 simultaneous processes and threads in total. Each gate file or live message is at most 16 MiB. Inputs guarantee that the required responses fit that limit in compact JSON with unescaped printable ASCII including one trailing LF. The limit includes all output bytes. JSON object order and whitespace do not matter. Arrays are ordered and numbers must be integers. Duplicate keys or extra fields are invalid.

## Paired settlements

An input with `RECONCILE.JSON` and no `closes` field represents two consecutive business dates. When `closes` is present the rolling settlement rules apply instead. The top level describes the open date. The subdirectory `CLOSED/` contains the nine legacy inputs and `GATES.JSON` for the previous date, plus a recovery journal only when `sealed` is present. The closed date’s own `CARRY.DAT` contains its original opening balances. Its original payments, reports, receipts and scans are final.

For a paired settlement, `RECONCILE.JSON` is a UTF-8 JSON object with three required fields, `bank`, `late` and `bulk`. The fields `windows` and `sealed` are independently optional. `bank` is the reported total of open-night ACH credits from 0 through 2,147,483,647 cents. `late` is an ordered array of batch objects for the closed date, each with an empty `scans` array except that an exact retry of a batch accepted at the original close may repeat its original scans. No late delivery adds a scan. `bulk` is a boolean indicating which input bounds apply. The aggregate amount may be inexact and gives no payee information. Partial records, when present, describe additional evidence about the same settlements.

### Original close

Without `sealed`, the closed transaction feed is complete before backstage refunds. There is no `CLOSED/RECOVERY.JSON`. The open `CARRY.DAT` is the original `CARRY.NEW` of that close. A history covers just the open date.

With `sealed`, both dates have a missing block. The closed journal is `CLOSED/RECOVERY.JSON`. It has the same layout and recovery rules as the open journal. Symbol numbering, transaction positions, shifts, claim slots, credit limits and targets are independent on the two dates. Each date starts at zero credit. On each date the recovered lines follow the intact transactions and precede any gate refunds. The open `CARRY.DAT` is empty because the original breakdown by venue is lost.

The `sealed` object has exactly three fields, all from the original close before any late deliveries.

- `ach` is the full array of ACH payments in ascending venue ID order. Each row is `[venue,cents]` with a five-character venue ID and a positive integer number of cents. Each paid venue occurs once.
- `cash` is the signed sum in cents of the unrestricted balances in the original closing carry.
- `reserve` is the nonnegative sum in cents of the reserves in that carry.

A closed history qualifies only if it satisfies its journal and its original settlement agrees exactly with all three fields and issues no checks. At least one such history exists. Each qualifying closed history supplies its own original `CARRY.NEW` as the open date’s balances before the adjustments below. A history for bank comparison and voting is now an ordered pair of qualifying closed and open histories. Its damage is the sum of their respective minimum qualifying damages.

### Liability on the closed date

The closed gate record covers the original batches followed by all late deliveries in order. The original keys, versions, scan minutes, acceptance rules and retry behavior continue across that boundary. The open gate has independent keys and versions.

On the closed date only, a pass with a valid live sale whose ID is the letter T followed by the pass has that sale’s final venue after accepted partner revisions as its financial owner. This includes a sale recovered in the closed history under consideration. Otherwise its owner is the scan venue. This rule applies to both the original and corrected close. All admission records, including the refund list, still identify the scan venue. The financial refund transaction names the owner. The amount and minute remain those of the scan.

The corrected close uses the original date, inputs and ticket history with the final corrected refund list in place of the original list. Original payments remain final even if a different amount would now have been payable.

For each venue, cash value is the amount that settlement itself pays by ACH or check plus its unrestricted closing balance. Reserve value is its closing holdback. A missing balance is zero. Each adjustment is the corrected value less the corresponding original value, in signed cents. The open night’s initial unrestricted balance and reserve include the respective adjustments exactly once, before its own returns, advances and transactions. An adjusted row with both values zero is absent. A new row has the closed business date. Existing rows keep their dates. Adjustments are opening balances and do not constitute open-night ticket activity.

### Which history the bank supports

The bank credit for a history is the sum of the amounts on the open date’s ACH entry detail records of type 6 under that history and the adjusted opening balances. All usual settlement rules apply, including current gate refunds.

Among qualifying histories with globally minimum damage, the aggregate bank error is the absolute difference in cents between open-night ACH credit and `bank`.

### Partial bank records

On paired nights, the input `RECONCILE.JSON` may contain an additional field `windows`. It is an array of zero, one or two partial bank records. Each record describes a possibly inexact subtotal for up to two whole ACH credits. The surviving records may overlap in date and routing information, but each payment can contribute to at most one record.

A record is `[first,last,routing,cents]`. Day 0 is the closed business date and day 1 the open business date. The integers `first` and `last` are inclusive day numbers with 0 ≤ first ≤ last ≤ 1. The routing pattern is a nine-character string. Each character is an ASCII digit or a question mark. Each question mark stands for any one digit of the receiving routing number, including its check digit. The field `cents` is an integer from 0 through 2,147,483,647 cents. Across the two venue masters, at most twelve distinct business date and venue ID combinations match at least one record's date and routing conditions.

A credit belongs to a record only if its business date and routing number match. A record may include zero, one or two credits. A credit may be absent from all records. No credit may be split or repeated. The business date is the control-card date of the issuing settlement, even when the bank effective date differs. Each ACH credit entry is separate. The closed date contributes the actual payments issued at that close. Paper checks, reserves and unpaid balances contribute no entries.

A record’s error is the absolute difference in cents between its stated amount and the sum of its assigned credits. The window errors of a history are the lexicographically smallest attainable list of record errors, sorted from largest to smallest, across all valid joint assignments of credits. A history is eligible exactly when it has minimum qualifying damage, the least absolute open-night bank error among histories with that damage, and the least list of window errors among histories tied on both. Missing or empty windows impose no further condition. A history counts once regardless of how many assignments achieve those errors.

The fair vote, every recovery field and all tie rules refer only to this eligible population. The five financial outputs, adjustments and recovery records must agree on the same winner.

### Voting when both dates have a missing block

With `sealed`, each distinct eligible pair counts once regardless of how many readings, paths, merges or credit assignments support it. An award schedule covers all closed shifts and slots followed by all open shifts and slots in their usual order. Each distinct eligible joint schedule has the same number of votes under the fair voting rule. The scale *L* uses the numbers of eligible pairs per joint schedule. Every pair contributes its full vote weight on both dates, including pairs sharing one date’s sequence.

The winning pair has the lexicographically smallest list of all slot risks across both dates sorted from largest to smallest. Ties favor the smallest sum of breaks over both dates, then the lexicographically smallest closed sequence including seals, then the lexicographically smallest open sequence including seals. Handoffs never cross a shift or date boundary.

### Reconciliation record

A paired settlement has eight required outputs. The usual seven describe the open night. The eighth is a regular UTF-8 file `RECONCILE.JSON` of at most 16 MiB including any trailing bytes. The gate JSON rules for keys, numbers, arrays and whitespace apply. It contains these five required fields.

- `gap` is the smallest absolute difference in cents among qualifying histories of minimum damage.
- `histories` is the number of distinct eligible histories before vote weighting.
- `credit` is the winning history’s actual open-night ACH credit in cents.
- `postings` is an array of `[venue, cash adjustment, reserve adjustment]` in ascending venue ID order. Each changed venue occurs once. A venue with two zero adjustments is absent.
- `closed` is the full five-field nightly gate object for the combined closed-date record, including responses to retries and rejected deliveries. Open-date deliveries never appear here.

When `windows` is present in the input, the output `RECONCILE.JSON` also contains `window_errors`, the winning list of errors in descending order. An empty `windows` array gives an empty `window_errors` array. The output omits `window_errors` exactly when the input omits `windows`. When `sealed` is present, the output `RECONCILE.JSON` also contains `closed_recovery`, the seven recovery fields for the closed date. Otherwise this field is absent. No other fields are permitted.

For a winning pair, `histories` counts distinct eligible pairs before vote weighting. Both recovery records have the same `count`, the total votes of all eligible pairs. Each date reports its own damage, support, pairs, choice, descending risks and breaks with the joint vote weights. The `closed` field remains the combined closed-date gate record. The `postings` are the adjustments due on the winning closed history.

### Paired input bounds

On each date there are at most 100 venues, 1,000 intact transactions, 1,000 partner revisions, 1,000 bank returns and 1,000 advance notices. Each date has at most 256 scans and 8,000 edits. Closed-date bounds include late deliveries. The maximum size of each reconciliation file is 16 MiB and the required output fits in compact JSON including a trailing LF. All venues affected by closed refunds are active on both dates. Settlement amounts on paired dates fit their production accounting fields, including adjusted opening balances and ACH entry amounts.

With `sealed`, every venue with a closed carry or affected by an adjustment is present on both dates. The closed journal has at most two shifts with at most two frames per gate per shift. At most 16 distinct closed histories satisfy the journal before the financial constraints, counting every damage level. Of the closed histories that also satisfy the original close, at most four have the least damage among those qualifying histories.

The following bounds apply only to the open date. With `bulk` false the open journal covers at most three shifts with at most two frames per gate per shift. At most 32 distinct qualifying open histories have minimum open damage before bank comparison.

With `bulk` true the open date has no intact transactions, revisions, returns, advances or gate deliveries. Every nonseal transaction string, including unused alternatives, is a valid positive one-ticket BO sale without foreign tender for the same show, time and active venue whose routing number is nonzero and passes the production check-digit test. IDs at different positions are distinct. Every seal string is empty. Every legal shift merge has exactly two surviving claims. There are at most four distinct surviving symbol sequences per shift and at most two distinct award vectors per shift. At most six shifts have more than one award vector. The difference between the greatest and least possible gross sales in any shift is at most 4,000 cents. The sum of these differences is at most 50,000 cents.

## Rolling settlements

A reconciliation with a `closes` array covers several consecutive business dates. Finance lost the daily venue balances. The bank preserved signed documents about individual credits, including payments cited in more than one document. Those signed amounts are binding. The estimate for the last date can be wrong.

For this form, `RECONCILE.JSON` is a UTF-8 JSON object with required fields `closes`, `bank`, `references` and `receipts`. The only optional field is `returns`. The dates are numbered from zero in chronological order. There are 3–24 dates. The final date is open. Each previous date has one object in `closes`, in date order. The only field of each such object is `late`, an array of deliveries subject to the same scan, edit, retry and rejection rules as a paired close. No late delivery creates an admission.

Each closed date has its own eleven nightly inputs in the corresponding two-digit directory `CLOSED/00/`, `CLOSED/01/` and so on. The open date has those inputs at the top level. Only date zero has supplied opening balances. The later `CARRY.DAT` files are empty. Every date has independent ticket IDs, transaction positions, journal state, credit limits, closing credit target, admission records and gate versions.

The financial owner and liability rules for a paired closed date apply at every closed date. Its original payments and gate receipts stay final. The original and corrected settlements for that date use the same opening balances and the same recovered tickets. The next date opens with the original carry and that date’s liability adjustments applied exactly once, with the same cash, reserve, carry date and zero-row rules as a paired settlement. A correction cannot change a previously issued payment. The open date uses the ordinary open-night refund rules.

### Signed payment documents

The `references` object maps each distinct name to `[date,routing]`. Names contain 1–16 uppercase ASCII letters or digits. The date is the integer index of one of the business dates, including possibly the open date. A routing pattern has nine characters. Each is an ASCII digit or a question mark matching one digit.

A name identifies one entire ACH credit entry of type 6 on its stated business date whose receiving routing number matches the pattern. Credits are from the original payments on closed dates and the proposed payments on the open date. The effective bank date is irrelevant. Two entries are distinct even if their amounts, routing numbers and trace numbers agree. Checks and retained balances are ineligible.

Each item of the `receipts` array is `[[name,...],cents]`. A document lists one or two distinct declared names and an exact positive subtotal. Every declared name appears on at least one document. Every occurrence of a name identifies the same credit. Different names identify different credits. Unnamed credits are allowed. Every document must hold simultaneously. Each listed credit contributes its full amount to each document containing its name. The credit occurs only once in the actual payment file.

### Returned payments

The optional `returns` object records payments the bank sent back. Each key names a declared reference on a closed date. At most one such name originates on any one date. Each value is a nonempty strictly increasing array of zero-based row numbers in the **following** business date’s `RETURNS.DAT`. A row number counts every 28-byte record from the start of that file. The first five bytes are the ASCII characters `?????` on exactly the listed rows. The object may be empty.

The first listed row for a name has a positive principal. That amount in cents must equal the entire original ACH credit identified by the name. The owner is the venue paid by that credit. The bank returned that money to the box office for reissue. The same venue ID belongs on every listed row for the name, including partial reversals. All other bytes, rows and file order are unchanged. The ordinary production rules for bank fees, revisions, reversals and warnings apply on the receiving date. The original and corrected closes of that date use the same restored bank feed.

### Which history controls settlement

A history consists of the complete surviving symbol sequences including seals in date order, together with the ordered list of returned payment owners. The owner list follows the original credit dates from earliest to latest. Different owner lists are different histories even when their symbol sequences and final balances agree. A history qualifies when each date meets its journal requirements and a single assignment of credits to names satisfies all documents, the first listed return principals and the history’s owner list simultaneously. At least one history qualifies. Its damage is the sum of the minimum qualifying journal damages for its date sequences. Each such history counts once regardless of how many readings, merges, paths or assignments of the other references support it. Different histories with identical payments remain distinct.

The eligible histories have the least total damage among qualifying histories and the smallest absolute open-date bank error among those with that damage. The bank estimate `bank` and the actual credit use the same definitions as in paired settlements. All eligible histories participate in a single vote. Each distinct eligible award schedule across the entire series receives equal weight under the fair voting rule. The schedule contains every date, shift and slot in order. The winning history has the lexicographically least descending list of all slot risks across all dates. Ties favor the least sum of breaks across the dates, then the lexicographically least series of complete sequences compared date by date, then the lexicographically least list of returned venue IDs in ASCII order. Handoffs never cross shifts or dates.

### Required outputs and limits

The seven ordinary outputs describe the open date. The eighth, `RECONCILE.JSON`, has six required fields and at most one additional field. Both reconciliation files have the 16 MiB limit and the JSON rules of a paired reconciliation. The rolling form never includes `window_errors`. The `gap`, `credit` and `histories` fields give the winning open-date bank error, actual open-date ACH total and number of distinct eligible series histories before weighting. The `closed`, `postings` and `closed_recovery` fields describe only the immediately preceding date. Both recovery records give the date’s damage, choice, support, pairs, risks and breaks under the full series vote. Both `count` fields equal the total votes across the series.

The output `RECONCILE.JSON` also contains `returns` exactly when the input contains `returns`. Its value is the winning array of `[name, venue ID]` pairs in ascending order of original credit date, one per returned name. An empty object in the input gives an empty array in the output.

Each date has at most eight venues, 40 intact transactions, 40 revisions, 40 bank returns, 40 advances, 32 scans, 256 edits, and two shifts. Each left and right journal contains one or two frames per shift. Counts on closed dates include late deliveries. Venue IDs are the same on all dates. All venues affected by closed refunds are active on every date. Every date has at most four distinct surviving symbol sequences satisfying its journal and credit requirements before financial evidence, across all damage levels and excluding return-owner choices. Each date has one or two distinct award schedules among those sequences. At most six dates have two. Across histories satisfying the journal rules and all signed documents through the preceding date, each date has at most eight possible adjusted opening balance files before processing its own returns. These files include carry dates and reserve amounts. Adjusted balances and all monetary amounts fit their production accounting fields. Report widths are unchanged.

There are 1–48 names and 1–96 documents. The names on any one document refer to the same date or two adjacent date indices. At most two names refer to any date. Each venue receives at most one ACH credit per date. For any possible settlement of a date with one name, at most three credits match its pattern. For a date with two names, at most two credits match either or both patterns in total. The provisional `bank` estimate is nonnegative. The estimate and all document amounts are integer cents no greater than 2,147,483,647. Ordinary runtime and storage limits apply.

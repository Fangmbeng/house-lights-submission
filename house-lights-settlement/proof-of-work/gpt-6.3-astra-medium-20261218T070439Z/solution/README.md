# House Lights

The nightly command is `python3 settle.py INPUT_DIR OUTPUT_DIR`. The live desk command is `python3 settle.py gates STATE_DIR`.

Each settlement is based on the restored transaction feed and corrected backstage admissions. The production batch and file assignments are in `legacy/`. The record layouts are in `legacy/copy/`. Each sample folder in `legacy/runs/` contains the corresponding `in/` and `out/` files.

Dated folders contain ordinary settlements. Folders p01 through p07 contain paired settlements, including the closed-night files, late deliveries and bank evidence. Examples p06 and p07 also have a missing transaction block on the earlier date.

Examples u01 and u02 cover three business dates with one returned bank payment. The top level contains the open date. Numbered subdirectories of CLOSED contain earlier dates.

## Running and testing

Use Python 3.12 on Linux. The application uses only the standard library.
Run the commands from this directory with existing input and output directories.
The live command reads one JSON request from standard input. Each live state
directory holds its own lock and accepted batch log. A write replaces the log
atomically before the command returns.

Run `python3 -m unittest -v` to compare all 16 supplied runs against their
production outputs and exercise concurrent live updates and retries.

## Implementation

- `gates.py` finds two independent approval chains with minimum-cost flow.
  It uses cost-neutral changes to select the first chain in ASCII order.
- `finance.py` implements ticket revisions, settlement, and fixed-width output.
  It uses integer cents and keeps fractional conversion and bank fee residues.
- `recovery.py` merges journal paths and counts optimal schedules by running
  credit. It computes vote weights with exact integer arithmetic.
- `bulk.py` counts orders by gross sales using polynomial coefficients.
- `settle.py` handles both commands and reconciles dates. For rolling runs it
  groups prefixes by opening balances, returned owner, possible named payment
  amounts and award schedule. This preserves histories while counting each
  history only once across alternative document assignments.

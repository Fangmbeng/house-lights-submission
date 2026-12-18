# House Lights

The nightly command is `python3 settle.py INPUT_DIR OUTPUT_DIR`. The live desk command is `python3 settle.py gates STATE_DIR`.

Each settlement is based on the restored transaction feed and corrected backstage admissions. The production batch and file assignments are in `legacy/`. The record layouts are in `legacy/copy/`. Each sample folder in `legacy/runs/` contains the corresponding `in/` and `out/` files.

Dated folders contain ordinary settlements. Folders p01 through p07 contain paired settlements, including the closed-night files, late deliveries and bank evidence. Examples p06 and p07 also have a missing transaction block on the earlier date.

Examples u01 and u02 cover three business dates with one returned bank payment. The top level contains the open date. Numbered subdirectories of CLOSED contain earlier dates.

from __future__ import annotations

import datetime as dt
import json
from recovery import solve
import ghost
import bank
import slips
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# COBOL data semantics
# --------------------------------------------------------------------------


def trunc_div(n: int, d: int) -> int:
    """Integer division truncating toward zero (COBOL without ROUNDED)."""
    q = abs(n) // d
    return -q if n < 0 else q


def round_div(n: int, d: int) -> int:
    """Integer division rounding half away from zero (COBOL ROUNDED)."""
    q = (abs(n) * 2 + d) // (2 * d)
    return -q if n < 0 else q


def fit(value: int, digits: int, signed: bool = True) -> int:
    """Store an integer (in the field's own units) into a field with `digits`
    digits: high-order digits are lost, and an unsigned field keeps the
    absolute value."""
    mag = abs(value) % (10 ** digits)
    if not signed:
        return mag
    return -mag if value < 0 else mag


def is_digits(s: str) -> bool:
    return len(s) > 0 and all("0" <= c <= "9" for c in s)


def numeric_unsigned(s: str) -> bool:
    """Class test NUMERIC on an unsigned DISPLAY field."""
    return is_digits(s)


def numeric_sign_leading_separate(s: str) -> bool:
    """Class test NUMERIC on a SIGN LEADING SEPARATE field."""
    return len(s) > 1 and s[0] in "+-" and is_digits(s[1:])


def sls_value(s: str) -> int:
    v = int(s[1:])
    return -v if s[0] == "-" else v


def overpunch(value: int, digits: int) -> str:
    """Signed DISPLAY field with a trailing embedded sign, as GnuCOBOL writes
    it on an ASCII machine: a negative value's last digit becomes p..y."""
    text = f"{abs(value) % 10 ** digits:0{digits}d}"
    if value < 0:
        text = text[:-1] + "pqrstuvwxy"[int(text[-1])]
    return text


def unsigned(value: int, digits: int) -> str:
    return f"{abs(value) % 10 ** digits:0{digits}d}"


def edit(value: int, picture: str, scale: int = 2, blank_when_zero: bool = False) -> str:
    """MOVE a number (an integer in units of 10**-scale) to a numeric-edited
    field.  Supports the symbols the batch uses: 9 Z * , . / floating $,
    trailing - and CR."""
    sign = ""
    body = picture
    if body.endswith("CR"):
        sign, body = "CR", body[:-2]
    elif body.endswith("-"):
        sign, body = "-", body[:-1]
    floating = body.count("$") > 1
    int_part, _, frac_part = body.partition(".")
    digit_syms = "9Z*$"

    def ndigits(part: str, skip_first_dollar: bool) -> int:
        n = sum(1 for c in part if c in digit_syms)
        return n - 1 if skip_first_dollar and "$" in part else n

    int_digits = ndigits(int_part, floating)
    frac_digits = ndigits(frac_part, False)

    mag = abs(value)
    if scale > frac_digits:
        mag //= 10 ** (scale - frac_digits)
    else:
        mag *= 10 ** (frac_digits - scale)
    limit = 10 ** (int_digits + frac_digits)
    # GnuCOBOL: the floating symbol's own position reads the source digit just
    # left of the field; when that lost digit is not zero, nothing is
    # suppressed. Elsewhere a value truncated to zero loses its sign.
    overflow = (mag // limit) % 10 != 0
    mag %= limit
    if floating and overflow:
        negative = value < 0
    else:
        negative = value < 0 and mag != 0
    width = len(picture)
    if blank_when_zero and mag == 0:
        return " " * width
    digits = iter(f"{mag:0{int_digits + frac_digits}d}")

    out: list[str] = []
    suppress = not (floating and overflow)
    first_dollar_seen = False
    fill = "*" if "*" in int_part else " "
    for c in body:
        if c == "$" and floating:
            if not first_dollar_seen:
                first_dollar_seen = True
                out.append(" ")
                continue
            d = next(digits)
            if suppress and d == "0":
                out.append(" ")
            else:
                suppress = False
                out.append(d)
        elif c in "Z*":
            d = next(digits)
            if suppress and d == "0":
                out.append(fill)
            else:
                suppress = False
                out.append(d)
        elif c == "9":
            suppress = False
            out.append(next(digits))
        elif c == ",":
            if suppress:
                out.append(fill)
            else:
                out.append(",")
        elif c == ".":
            suppress = False
            out.append(".")
        elif c == "/":
            out.append("/")
        else:
            raise ValueError(f"unsupported picture symbol {c!r} in {picture}")
    if floating:
        # the currency sign goes immediately left of the first character shown
        first = next(i for i, ch in enumerate(out) if ch != " ")
        out[max(first - 1, 0)] = "$"
    if sign == "CR":
        out.append("CR" if negative else "  ")
    elif sign == "-":
        out.append("-" if negative else " ")
    text = "".join(out)
    assert len(text) == width, (picture, text)
    return text


def date_valid(yyyymmdd: str) -> bool:
    """FUNCTION TEST-DATE-YYYYMMDD returns zero."""
    y, m, d = int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:])
    if not 1601 <= y <= 9999:
        return False
    try:
        dt.date(y, m, d)
    except ValueError:
        return False
    return True


# --------------------------------------------------------------------------
# files
# --------------------------------------------------------------------------


def read_records(path: Path, length: int) -> list[str]:
    """LINE SEQUENTIAL read: a short line is padded with spaces; the rest of
    a long line is read as the next record."""
    records = []
    data = path.read_bytes().decode("latin-1")
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for line in lines:
        for start in range(0, max(len(line), 1), length):
            records.append(line[start:start + length].ljust(length))
    return records


class LineFile:
    """LINE SEQUENTIAL output: trailing spaces are dropped from each record."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, record: str) -> None:
        self.parts.append(record.rstrip(" ") + "\n")

    def text(self) -> str:
        return "".join(self.parts)


class PrintFile:
    """LINE SEQUENTIAL output written only with WRITE ... AFTER ADVANCING:
    the advance comes before each record and the file ends with a newline."""

    def __init__(self) -> None:
        self.parts: list[str] = []

    def write(self, record: str, lines: int | None = 1) -> None:
        self.parts.append(("\f" if lines is None else "\n" * lines) + record.rstrip(" "))

    def text(self) -> str:
        return "".join(self.parts) + "\n" if self.parts else ""


# --------------------------------------------------------------------------
# reference data
# --------------------------------------------------------------------------

HOLIDAYS = {"20261126", "20261225", "20270101", "20270118", "20270215", "20270531",
            "20270705", "20270906", "20271011", "20271111", "20271125", "20271224"}

REGIONS = [("NE ", "NORTHEAST"), ("MA ", "MID-ATLANTIC"), ("SE ", "SOUTHEAST"),
           ("MW ", "MIDWEST"), ("SW ", "SOUTHWEST"), ("PC ", "PACIFIC")]

ODFI = "99900000"
COMPANY_ID = "1846002317"


class Venue:
    def __init__(self, r: str) -> None:
        self.id = r[0:5]
        self.name = r[5:35]
        self.region = r[35:38]
        self.plan = r[38:42]
        self.juris = r[42:46]
        self.status = r[46]
        self.hold_pct = int(r[47:50])          # thousandths
        self.min_payout = int(r[50:56])        # cents
        self.pay_method = r[56]
        self.routing = r[57:66]
        self.account = r[66:83]
        self.acct_type = r[83]
        self.has_carry = False
        self.carry_bal = 0
        self.carry_hold = 0
        self.carry_date = "00000000"
        self.advance = self.advance_count = self.advance_lines = 0
        self.return_lines = 0
        self.return_amt = 0
        self.bank_fee = 0
        self.activity = False
        self.dropped = False
        self.payment = 0
        self.new_bal = 0
        self.new_hold = 0

    @property
    def active(self) -> bool:
        return self.status == "A"

    @property
    def suspended(self) -> bool:
        return self.status == "S"

    @property
    def closed(self) -> bool:
        return self.status == "C"


class Plan:
    def __init__(self, r: str) -> None:
        self.code = r[0:4]
        self.per_ticket = int(r[4:7])          # cents
        self.tier_count = int(r[7])
        self.tiers = [(int(r[8 + 13 * i: 17 + 13 * i]), int(r[17 + 13 * i: 21 + 13 * i]))
                      for i in range(3)]       # (limit cents, pct ten-thousandths)
        self.cap = int(r[47:54])
        self.floor = int(r[54:59])
        self.refund_pct = int(r[59:63])
        self.cb_fee = int(r[63:67])


class Txn:
    def __init__(self, r: str) -> None:
        self.raw = r
        self.id = r[0:10]
        self.venue = r[10:15]
        self.show_date = r[15:23]
        self.show_time = r[23:27]
        self.type = r[27]
        self.qty_x = r[28:31]
        self.amount_x = r[31:41]
        self.channel = r[41:43]


# --------------------------------------------------------------------------
# report lines (layouts from RPTLINES.cpy)
# --------------------------------------------------------------------------

HDG_3 = ("  SHOW DATE TIME   SOLD COMP  REF"
         "       GROSS    REFUNDS  CHARGEBKS"
         "    NET SALES       TAX  ISSUED")
HDG_4 = "  " + "-" * 96


def x(text: str, n: int) -> str:
    """MOVE to PIC X(n): left-justified, truncated or space-filled."""
    return text[:n].ljust(n)


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------


class RevisionWindow:
    def __init__(self, batch):
        self.batch = batch
        data = (batch.in_dir / "ADJUST.DAT").read_bytes()
        self.rows = [data[i:i+36] for i in range(0, len(data), 36)]
        self.rows.sort(key=lambda row: row[:10])
        self.position = 0

    def pending(self):
        return self.position < len(self.rows)

    def target(self):
        return self.rows[self.position][:10].decode("latin-1")

    def read(self):
        row = self.rows[self.position]
        self.position += 1

        def packed(field):
            n = int(field.hex()[:-1])
            return -n if field[-1] & 15 == 13 else n

        return (row[:10].decode("latin-1"), row[10:15].decode("latin-1"),
                row[15:20].decode("latin-1"), chr(row[20]), packed(row[21:23]),
                packed(row[23:25]), row[25:29].decode("ascii"), packed(row[29:31]),
                packed(row[31:36]))

    def unmatched(self, through=None):
        while self.pending() and (through is None or self.target() < through):
            tid, owner, *_, amount = self.read()
            self.batch.warn("W17", "REVISION - NO VALID TICKET", owner, tid,
                            edit(amount, "ZZZ,ZZ9.99-"))

    def revise(self, ticket, amount):
        revision = 0
        void = False
        while self.pending() and self.target() == ticket.id:
            tid, owner, dest, action, number, prior, at, qty, value = self.read()
            if at > self.batch.run_time:
                code, reason = "W18", "AFTER CUTOFF"
            elif ticket.type not in ("S", "R"):
                code, reason = "W19", "INELIGIBLE TYPE"
            elif prior != revision or number <= revision:
                code, reason = "W20", "STALE VERSION"
            elif owner != ticket.venue:
                code, reason = "W21", "WRONG OWNER"
            elif void != (action == "R") or (action == "W" and
                                            (dest != owner or qty or value)):
                code, reason = "W22", "INVALID ACTION"
            elif action == "W":
                revision, void = number, True
                continue
            elif dest not in self.batch.venue_by_id:
                code, reason = "W23", "UNKNOWN VENUE"
            elif ticket.type == "S" and self.batch.venue_by_id[dest].closed:
                code, reason = "W24", "VENUE CLOSED"
            else:
                revised = value + (amount if action == "A" else 0)
                units = qty + (int(ticket.qty_x) if action == "A" else 0)
                if (1 <= units <= 999 and abs(revised) <= 999999999
                        and (revised >= 0 if ticket.type == "S" else revised <= 0)):
                    ticket.venue = dest
                    ticket.qty_x = str(units)
                    amount = revised
                    revision, void = number, False
                    continue
                code, reason = "W25", "INVALID TOTALS"
            self.batch.warn(code, "REVISION - " + reason, owner, tid, edit(value, "ZZZ,ZZ9.99-"))
        return None if void else amount


def printed_advice(venue, serial, form, amount, basis):
    bank, slot, rev = serial[0], serial[1:3], serial[3:]
    ticket = f"{bank}/{slot}/{rev}"
    if form == "A":
        identity = venue + "/" + ticket
        principal = edit(amount, "$$$,$$9.99CR")
        volume = edit(basis, "$$$,$$$,$$9.99")
    elif form == "B":
        identity = f"{venue}-{bank}{int(slot):2d}-{int(rev):3d}"
        principal = edit(amount, "***,**9.99CR").replace("CR", "DB")
        volume = edit(basis, "ZZZ,ZZ9.99-", blank_when_zero=True)
    elif form == "C":
        identity = ticket + " " + venue
        principal = ("-" if amount < 0 else "+") + edit(abs(amount),
                        "999,999.99" if abs(amount) >= 100000000 else "ZZZ,ZZ9.99")
        volume = edit(abs(basis), "ZZZ,ZZZ,ZZ9.9") + ("-" if basis < 0 else " ")
    else:
        identity = f"{bank}:{int(slot):2d}:{int(rev):3d} {venue}"
        principal = edit(amount, "ZZZ,ZZ9.99-", blank_when_zero=True)
        volume = edit(basis, "***,***,**9CR").replace("CR", "DB")
    return identity.ljust(14) + principal.ljust(14) + volume.ljust(14)


def post_advice(batch):
    revisions = {}
    for row in read_records(batch.in_dir / "ADVICE.DAT", 76):
        venue, serial, form = row[:5], row[5:11], row[11]
        amount, basis = sls_value(row[12:22]), sls_value(row[22:34])
        key, revision = serial[:3], int(serial[3:])
        v = batch.venue_by_id.get(venue)
        last, owner, previous = revisions.get(key, (0, "", 0))
        if v is None:
            code, problem = "W26", "UNKNOWN VENUE"
        elif revision <= last:
            code, problem = "W27", "STALE ADVICE"
        elif last and owner != venue:
            code, problem = "W28", "VENUE CONFLICT"
        elif row[34:] != printed_advice(venue, serial, form, amount, basis):
            code, problem = "W29", "STUB MISMATCH"
        else:
            revisions[key] = revision, venue, amount
            v.advance = fit(v.advance + amount - previous, 11)
            v.advance_count += 1
            v.advance_lines = 1
            if not v.has_carry:
                v.has_carry, v.carry_date = True, batch.bus_date
            continue
        batch.warn(code, "ADVANCE - " + problem, venue, serial, edit(amount, "ZZZ,ZZ9.99-"))


class Settlement:
    BODY_LIMIT = 56

    def __init__(self, in_dir: Path) -> None:
        self.in_dir = in_dir
        self.stmt = PrintFile()
        self.gl = LineFile()
        self.carry_out = LineFile()
        self.excp = LineFile()
        self.ach: list[str] = []
        self.page_no = 0
        self.line_ctr = 0
        self.section = ""
        self.errors = 0
        self.warnings = 0
        self.g = dict(read=0, settled=0, rejected=0, kiosk=0, venues=0, net=0, fees=0, tax=0,
                      hold=0, release=0, ach_count=0, ach_total=0, chk_count=0, chk_total=0,
                      carried=0, written_off=0)
        self.gl_count = 0
        self.gl_debits = 0
        self.gl_credits = 0
        self.entry_hash = 0
        self.entry_count = 0
        self.ach_credit_total = 0

    # ---- start of run -----------------------------------------------------

    def initialize(self, postings=(), date=None, carry_rows=None) -> None:
        ctl = read_records(self.in_dir / "CONTROL.DAT", 40)[0]
        self.bus_date = ctl[0:8]
        self.run_no = ctl[8:12]
        self.run_time = ctl[12:16]
        self.file_id_mod = ctl[16]
        self.check_no = int(ctl[17:23])
        self.trace_seq = int(ctl[23:30])
        if not date_valid(self.bus_date):
            raise SystemExit(f"SETTLE: BAD BUSINESS DATE {self.bus_date}")
        bus = dt.date(int(self.bus_date[:4]), int(self.bus_date[4:6]), int(self.bus_date[6:]))
        self.month_end = bus == dt.date.max or (bus + dt.timedelta(days=1)).month != bus.month
        eff = bus
        while True:
            if eff == dt.date.max:
                self.eff_date = "00000000"
                break
            eff += dt.timedelta(days=1)
            if eff.weekday() >= 5 or eff.strftime("%Y%m%d") in HOLIDAYS:
                continue
            self.eff_date = eff.strftime("%Y%m%d")
            break
        self.excp.write("SETTLEMENT EXCEPTIONS  BUSINESS DATE " + self.bus_date)

        self.venues = [Venue(r) for r in read_records(self.in_dir / "VENUES.DAT", 84)]
        self.venue_by_id = {v.id: v for v in self.venues}
        self.plans = {p.code: p for p in (Plan(r) for r in read_records(self.in_dir / "FEEPLAN.DAT", 67))}
        self.rates = []
        for r in read_records(self.in_dir / "TAXRATE.DAT", 35):
            yy = int(r[4:6])
            self.rates.append((r[0:4], ("20" if yy < 50 else "19") + r[4:10], int(r[10:15])))
        if carry_rows is None:
            carry_rows = read_records(self.in_dir / "CARRY.DAT", 32)
        for r in carry_rows:
            v = self.venue_by_id.get(r[0:5])
            balance = sls_value(r[5:15])
            if v is None:
                self.warn("W06", "CARRIED BALANCE - UNKNOWN VENUE", venue=r[0:5],
                          amount=edit(balance, "ZZZ,ZZ9.99-"))
                continue
            v.has_carry = True
            v.carry_bal = balance
            v.carry_hold = int(r[15:24])
            v.carry_date = r[24:32]
        for code, amount, reserve in postings:
            venue = self.venue_by_id[code]
            if not venue.has_carry:
                venue.carry_date = date
            venue.carry_bal += amount
            venue.carry_hold += reserve
            venue.has_carry = bool(venue.carry_bal or venue.carry_hold)
        self.returns()
        post_advice(self)

        self.ach.append("1" + "01" + " 999000001" + COMPANY_ID + self.bus_date[2:8] + self.run_time
                        + self.file_id_mod + "094" + "10" + "1" + x("CITY CLEARING BANK", 23)
                        + x("HOUSE LIGHTS BOX OFFICE", 23) + " " * 8)
        desc_date = self.bus_date[4:6] + self.bus_date[6:8] + self.bus_date[2:4]
        self.ach.append("5" + "220" + x("HOUSE LIGHTS", 16) + " " * 20 + COMPANY_ID + "CCD"
                        + "SETTLEMENT" + desc_date + self.eff_date[2:8] + "   " + "1" + ODFI
                        + f"{int(self.run_no):07d}")

    def returns(self) -> None:
        slots = {}
        residue = [0] * 5
        data = (self.in_dir / "RETURNS.DAT").read_bytes()
        for offset in range(0, len(data), 28):
            row = data[offset:offset + 28]
            key, bank, slot, trace = (row[:5].decode("latin-1"), int(row[5:6]),
                                      int(row[6:8]), row[8:18].decode("latin-1"))
            if key == "?????" and hasattr(self, "returned_venues"):
                key = self.returned_venues[offset // 28]
            sequence = int(row[18:20].hex()[:-1])
            amount = int(row[20:25].hex()[:-1]) * (-1 if row[24] & 15 == 13 else 1)
            quote = int(row[25:28].hex()[:-1])
            last, owner, ref, balance, rate = slots.get((bank, slot), (0, "", "", 0, 0))
            v = self.venue_by_id.get(key)
            detail = amount
            if v is None:
                code, reason = "W09", "UNKNOWN VENUE"
            elif sequence <= last:
                code, reason = "W10", "STALE SEQUENCE"
            elif amount == 0:
                code, reason = "W11", "ZERO PRINCIPAL"
            elif not balance and amount < 0:
                code, reason = "W12", "NO OPEN ITEM"
            elif balance and (owner, ref) != (key, trace):
                code, reason = "W13", "ITEM CONFLICT"
            else:
                code = ""
                if not balance:
                    rate = quote
                if amount < -balance:
                    amount = detail = -balance
                    code, reason = "W14", "REVERSAL LIMITED"
                raw = amount * rate + residue[bank]
                fee = round_div(raw, 100000)
                if amount > 0 and rate != quote:
                    code, reason = "W15", "FEE ADJUSTMENT"
                    detail = fee - round_div(amount * quote + residue[bank], 100000)
                residue[bank] = raw - fee * 100000
                slots[bank, slot] = sequence, key, trace, balance + amount, rate
                v.return_amt = fit(v.return_amt + amount, 11)
                v.bank_fee = fit(v.bank_fee + fee, 11)
                v.return_lines = 1
                if not v.has_carry:
                    v.has_carry = True
                    v.carry_date = self.bus_date
            if code:
                self.warn(code, "ACH RETURN - " + reason, key, trace, edit(detail, "ZZZ,ZZ9.99-"))

    # ---- exceptions -------------------------------------------------------

    def exception_line(self, code: str, tid: str, venue: str, text: str, amount: str) -> None:
        self.excp.write(x(code, 3) + " " + x(tid, 10) + " " + x(venue, 5) + " " + x(text, 32)
                        + " " + x(amount, 14))

    def reject(self, t: Txn, code: str, text: str) -> None:
        self.g["rejected"] += 1
        self.errors = (self.errors + 1) % 100000
        self.exception_line(code, t.id, t.venue, text, t.amount_x)

    def warn(self, code: str, text: str, venue: str = "", tid: str = "", amount: str = "") -> None:
        self.warnings = (self.warnings + 1) % 100000
        self.exception_line(code, tid, venue, text, amount)

    # ---- edit the transactions -------------------------------------------

    def validate(self, recovered=(), data=None, owners=None, gate_report=None) -> list[tuple]:
        records = read_records(self.in_dir / "TRANS.DAT", 50)
        if recovered is not None:
            if recovered:
                self.journal, self.findings = recovered
            else:
                self.journal = json.loads((self.in_dir / "RECOVERY.JSON").read_bytes())
                self.findings = solve(self.journal)
            for i, symbol in enumerate(self.findings["choice"]):
                ticket = self.journal["records"][symbol][i]
                if ticket:
                    records.append(ticket.ljust(50))
        if data is None:
            data = json.loads((self.in_dir / "GATES.JSON").read_bytes())
        self.gates = ghost.solve(data) if gate_report is None else gate_report
        minutes = {row[0]: row[1]
                   for batch, receipt in zip(data["batches"], self.gates["receipts"])
                   if "error" not in receipt for row in batch["scans"]}
        for ticket, venue, cents in self.gates["refunds"]:
            if owners:
                venue = owners.get(ticket, venue)
            hour, minute = divmod(minutes[ticket], 60)
            records.append(f"G{ticket}{venue}{self.bus_date}{hour:02d}{minute:02d}R001{-cents:+010d}GP".ljust(50))
        records.sort(key=lambda r: r[0:10].encode("latin-1"))     # stable: duplicates keep order
        released = []
        fractions = [0] * 100
        revisions = RevisionWindow(self)
        self.withdrawals = 0
        prev_id = " " * 10
        for r in records:
            t = Txn(r)
            self.g["read"] += 1
            revisions.unmatched(t.id)
            if t.id == prev_id:
                self.reject(t, "E04", "DUPLICATE TRANSACTION ID")
                continue
            prev_id = t.id
            if not (numeric_sign_leading_separate(t.amount_x) and numeric_unsigned(t.qty_x)
                    and numeric_unsigned(t.show_date) and numeric_unsigned(t.show_time)):
                self.reject(t, "E01", "NON-NUMERIC FIELD")
                continue
            v = self.venue_by_id.get(t.venue)
            if v is None:
                self.reject(t, "E02", "UNKNOWN VENUE")
                continue
            if t.type not in "SRCKX" or t.type == "":
                self.reject(t, "E03", "INVALID TRANSACTION TYPE")
                continue
            amount = sls_value(t.amount_x)
            if ((t.type == "S" and amount < 0) or (t.type == "R" and amount > 0)
                    or (t.type == "C" and amount > 0) or (t.type == "K" and amount != 0)):
                self.reject(t, "E05", "AMOUNT SIGN INVALID FOR TYPE")
                continue
            if not date_valid(t.show_date) or int(t.show_time) > 2359:
                self.reject(t, "E06", "INVALID SHOW DATE OR TIME")
                continue
            if t.type == "S" and t.show_date < self.bus_date:
                self.reject(t, "E07", "SALE FOR A PAST SHOW")
                continue
            if t.type == "S" and v.closed:
                self.reject(t, "E08", "SALE AT A CLOSED VENUE")
                continue
            amount = revisions.revise(t, amount)
            if amount is None:
                self.withdrawals += 1
                continue
            v = self.venue_by_id[t.venue]
            if r[43:50] != " " * 7 and amount:
                desk, rate = int(r[43:45]), int(r[45:50])
                local = amount * rate if desk < 50 else trunc_div(amount * 100000000, rate)
                local = fit(local, 15)
                tender = fit(round_div(local, 10000), 11)
                local = fit(local + fractions[desk], 15)
                booked = fit(round_div(local, 10000), 11)
                fractions[desk] = fit(local - booked * 10000, 7)
                amount = fit(booked, 9)
                if tender != booked:
                    self.warn("W16", "FOREIGN TENDER - RATE ADJUSTMENT",
                              venue=t.venue, tid=t.id, amount=edit(amount, "ZZZ,ZZ9.99-"))
            released.append((v.region, t.venue, t.show_date, t.show_time, t.id, t.type,
                             int(t.qty_x), amount, t.channel, v))
        revisions.unmatched()
        released.sort(key=lambda s: (s[0], s[1], s[2], s[3]))       # stable
        return released

    # ---- printing ---------------------------------------------------------

    def new_page(self) -> None:
        self.page_no += 1
        self.stmt.write("HOUSE LIGHTS BOX OFFICE".ljust(24) + " " * 30
                        + "NIGHTLY VENUE SETTLEMENT" + " " * 42 + "PAGE "
                        + edit(self.page_no, "ZZZ9", 0), None)
        mdy = self.bus_date[4:6] + self.bus_date[6:8] + self.bus_date[0:4]
        self.stmt.write("BUSINESS DATE " + edit(int(mdy), "99/99/9999", 0) + " " * 6 + "RUN "
                        + self.run_no + " " * 6 + x(self.section, 40), 1)
        self.stmt.write(HDG_3, 2)
        self.stmt.write(HDG_4, 1)
        self.line_ctr = 5

    def venue_header(self, v: Venue) -> None:
        status = {"A": "ACTIVE", "S": "SUSPENDED", "C": "CLOSED"}.get(v.status, v.status)
        self.stmt.write("VENUE " + v.id + "  " + v.name + "  PLAN " + v.plan + "  JURIS "
                        + v.juris + "  STATUS " + x(status, 9), 2)
        self.line_ctr += 2

    # ---- settlement -------------------------------------------------------

    def settle(self, records: list[tuple]) -> None:
        cur_region = cur_venue = None
        cur_show = None
        for s in records:
            region, venue, show_date, show_time = s[0], s[1], s[2], s[3]
            if cur_region is None:
                self.start_region(region)
                self.start_venue(s[9])
                self.start_show(show_date, show_time)
            elif region != cur_region:
                self.show_break()
                self.venue_break()
                self.region_break()
                self.start_region(region)
                self.start_venue(s[9])
                self.start_show(show_date, show_time)
            elif venue != cur_venue:
                self.show_break()
                self.venue_break()
                self.start_venue(s[9])
                self.start_show(show_date, show_time)
            elif (show_date, show_time) != cur_show:
                self.show_break()
                self.start_show(show_date, show_time)
            cur_region, cur_venue, cur_show = region, venue, (show_date, show_time)
            self.accumulate(s)
            self.g["settled"] += 1
        if cur_region is not None:
            self.show_break()
            self.venue_break()
            self.region_break()

    def start_region(self, region: str) -> None:
        self.region = region
        self.r = dict(venues=0, net=0, fees=0, tax=0, paid=0)
        name = next((n for c, n in REGIONS if c == region), None)
        self.section = ("REGION " + region + x(name, 20)) if name else ("REGION " + region + "UNKNOWN")
        self.new_page()

    def region_break(self) -> None:
        if self.line_ctr + 2 > self.BODY_LIMIT:
            self.new_page()
        r = self.r
        self.stmt.write("  REGION " + self.region + " TOTALS " + "VENUES " + edit(r["venues"], "ZZ9", 0)
                        + "  NET SALES " + edit(r["net"], "Z,ZZZ,ZZ9.99-")
                        + "  FEES " + edit(r["fees"], "ZZZ,ZZ9.99-")
                        + "  TAX " + edit(r["tax"], "ZZZ,ZZ9.99-")
                        + "  PAID " + edit(r["paid"], "$$,$$$,$$9.99"), 2)
        self.line_ctr += 2

    def start_venue(self, v: Venue) -> None:
        self.v = v
        self.vt = dict(sold=0, cb_count=0, gross=0, refunds=0, chgbk=0, exch=0, net=0, tax=0,
                       fee=0, hold=0, hold_bal=0, release=0, carry_in=0, payable=0, paid=0,
                       carry_out=0, write_off=0)
        self.disposition = ""
        if self.line_ctr + 3 > self.BODY_LIMIT:
            self.new_page()
        self.venue_header(v)

    def start_show(self, show_date: str, show_time: str) -> None:
        self.show_date, self.show_time = show_date, show_time
        self.sh = dict(sold=0, comp=0, ref_qty=0, issued=0, kiosk=0, cb_count=0,
                       gross=0, refunds=0, chgbk=0, exch=0)

    def accumulate(self, s: tuple) -> None:
        _, venue, _, _, tid, kind, qty, amount, channel, _ = s
        sh = self.sh
        if kind == "S":
            sh["sold"] = (sh["sold"] + qty) % 100000
            sh["gross"] = fit(sh["gross"] + amount, 11)
        elif kind == "K":
            sh["comp"] = (sh["comp"] + qty) % 100000
        elif kind == "R":
            sh["ref_qty"] = (sh["ref_qty"] + qty) % 100000
            sh["refunds"] = fit(sh["refunds"] + amount, 11)
            return
        elif kind == "C":
            sh["chgbk"] = fit(sh["chgbk"] + amount, 11)
            sh["cb_count"] = (sh["cb_count"] + 1) % 1000
            if amount < -50000:
                self.warn("W01", "CHARGEBACK OVER 500.00 - REVIEW", venue=venue, tid=tid,
                          amount=edit(amount, "ZZZ,ZZ9.99-"))
            return
        else:  # exchange: only the price difference; issued only when a kiosk prints
            sh["exch"] = fit(sh["exch"] + amount, 11)
            if channel != "KS":
                return
        # 3215-ISSUED: NEXT SENTENCE leaves the paragraph, skipping the issued count too
        if channel == "KS":
            if amount == 0:
                return
            sh["kiosk"] = (sh["kiosk"] + 1) % 100000
        sh["issued"] = (sh["issued"] + qty) % 100000

    def tax_rate(self, net: int) -> int:
        best, rate, found = "00000000", 0, False
        for juris, eff, r in self.rates:
            if juris == self.v.juris and eff <= self.show_date and eff > best:
                best, rate, found = eff, r, True
        if not found and net != 0:
            self.warn("W05", "NO TAX RATE FOR SHOW DATE", venue=self.v.id, tid=self.show_date,
                      amount=edit(net, "ZZZ,ZZ9.99-"))
        return rate

    def show_break(self) -> None:
        sh = self.sh
        net = fit(sh["gross"] + sh["refunds"] + sh["chgbk"] + sh["exch"], 11)
        rate = self.tax_rate(net)
        tax = fit(round_div(net * rate, 100000), 9)
        if self.line_ctr >= self.BODY_LIMIT:
            self.new_page()
        mdy = self.show_date[4:6] + self.show_date[6:8] + self.show_date[2:4]
        self.stmt.write("  " + edit(int(mdy), "99/99/99", 0) + " " + self.show_time[:2] + ":"
                        + self.show_time[2:] + "  " + edit(sh["sold"], "ZZZ9", 0)
                        + " " + edit(sh["comp"], "ZZZ9", 0) + " " + edit(sh["ref_qty"], "ZZZ9", 0)
                        + "  " + edit(sh["gross"], "ZZZ,ZZ9.99")
                        + "  " + edit(sh["refunds"], "ZZ,ZZ9.99", blank_when_zero=True)
                        + "  " + edit(sh["chgbk"], "ZZ,ZZ9.99", blank_when_zero=True)
                        + "  " + edit(net, "ZZZ,ZZ9.99-") + "  " + edit(tax, "Z,ZZ9.99-")
                        + "  " + edit(sh["issued"], "ZZZZ9", 0), 1)
        self.line_ctr += 1
        vt = self.vt
        vt["sold"] = fit(vt["sold"] + sh["sold"], 7)
        vt["cb_count"] = fit(vt["cb_count"] + sh["cb_count"], 5)
        vt["gross"] = fit(vt["gross"] + sh["gross"], 11)
        vt["refunds"] = fit(vt["refunds"] + sh["refunds"], 11)
        vt["chgbk"] = fit(vt["chgbk"] + sh["chgbk"], 11)
        vt["exch"] = fit(vt["exch"] + sh["exch"], 11)
        vt["tax"] = fit(vt["tax"] + tax, 11)
        self.g["kiosk"] += sh["kiosk"]

    def fees(self) -> None:
        vt, v = self.vt, self.v
        plan = self.plans.get(v.plan)
        if plan is None:
            self.warn("W08", "FEE PLAN NOT ON FILE - NO FEES", venue=v.id)
            vt["fee"] = 0
            return
        fee = fit(vt["sold"] * plan.per_ticket, 11)
        if vt["net"] > 0:
            tier = plan.tier_count
            for t in range(plan.tier_count, 0, -1):
                if vt["net"] < plan.tiers[t - 1][0]:
                    tier = t
            percentage = fit(trunc_div(vt["net"] * plan.tiers[tier - 1][1], 10000), 11)
            fee = fit(fee + percentage, 11)
        if plan.cap > 0 and fee > plan.cap:
            fee = plan.cap
        if vt["sold"] > 0 and fee < plan.floor:
            fee = plan.floor
        refund = fit(trunc_div(vt["refunds"] * plan.refund_pct, 10000), 11)
        fee = fit(fee - refund, 11)
        chargebacks = fit(vt["cb_count"] * plan.cb_fee, 11)
        vt["fee"] = fit(fee + chargebacks, 11)

    def venue_break(self) -> None:
        v, vt = self.v, self.vt
        v.activity = True
        self.r["venues"] += 1
        self.g["venues"] += 1
        vt["net"] = fit(vt["gross"] + vt["refunds"] + vt["chgbk"] + vt["exch"], 11)
        self.fees()
        # The legacy test "VT-STATUS NOT = 'S' OR 'C'" is true for every venue.
        if vt["net"] > 0:
            vt["hold"] = fit(trunc_div((vt["net"] - vt["fee"] - vt["tax"]) * v.hold_pct, 1000),
                             11, signed=False)
        self.carry()
        self.disposition_()
        v.new_bal, v.new_hold = vt["carry_out"], vt["hold_bal"]
        self.venue_summary()
        self.post_gl()
        self.r["net"] = fit(self.r["net"] + vt["net"], 13)
        self.g["net"] = fit(self.g["net"] + vt["net"], 13)
        self.r["fees"] = fit(self.r["fees"] + vt["fee"], 13)
        self.g["fees"] = fit(self.g["fees"] + vt["fee"], 13)
        self.r["tax"] = fit(self.r["tax"] + vt["tax"], 13)
        self.g["tax"] = fit(self.g["tax"] + vt["tax"], 13)
        self.r["paid"] = fit(self.r["paid"] + vt["paid"], 13)
        self.g["hold"] = fit(self.g["hold"] + vt["hold"], 13)
        self.g["release"] = fit(self.g["release"] + vt["release"], 13)
        self.g["carried"] = fit(self.g["carried"] + vt["carry_out"], 13)

    def carry(self) -> None:
        v, vt = self.v, self.vt
        vt["carry_in"] = v.carry_bal
        vt["hold_bal"] = fit(v.carry_hold + vt["hold"], 11, signed=False)
        vt["release"] = 0
        if v.closed or (self.month_end and v.active):
            vt["release"] = vt["hold_bal"]
            vt["hold_bal"] = 0
        vt["payable"] = fit(vt["net"] - vt["fee"] - vt["tax"] - vt["hold"] + vt["carry_in"]
                             + vt["release"] + v.return_amt - v.bank_fee + v.advance, 11)

    def disposition_(self) -> None:
        v, vt = self.v, self.vt
        self.disposition = ""
        vt["paid"] = vt["carry_out"] = vt["write_off"] = 0
        payable = vt["payable"]
        if v.suspended:
            self.disposition = "PAYMENT SUSPENDED - CARRIED FORWARD"
        elif v.closed:
            v.dropped = True
            if payable > 0:
                self.pay()
            elif payable < 0:
                self.write_off()
            # falls through into the carry-forward paragraph
        elif payable >= v.min_payout and payable > 0:
            self.pay()
            return
        vt["carry_out"] = payable
        if payable < 0:
            self.warn("W02", "NEGATIVE BALANCE CARRIED", venue=v.id,
                      amount=edit(payable, "ZZZ,ZZ9.99-"))
            if not self.disposition:
                self.disposition = "OWED BY VENUE - CARRIED FORWARD " + edit(payable, "ZZZ,ZZ9.99")
        elif payable > 0 and v.active:
            self.warn("W04", "BELOW MINIMUM PAYOUT - CARRIED", venue=v.id,
                      amount=edit(payable, "ZZZ,ZZ9.99-"))
            if not self.disposition:
                self.disposition = "BELOW MINIMUM - CARRIED FORWARD " + edit(payable, "ZZZ,ZZ9.99")

    def pay(self) -> None:
        v, vt = self.v, self.vt
        v.payment = vt["paid"] = vt["payable"]
        if v.pay_method == "K" or v.routing == "000000000":
            self.check()
            return
        d = [int(c) for c in v.routing]
        aba = 3 * (d[0] + d[3] + d[6]) + 7 * (d[1] + d[4] + d[7]) + d[2] + d[5] + d[8]
        if aba % 10 != 0:
            self.warn("W07", "ROUTING NO. INVALID - CHECK SENT", venue=v.id,
                      amount=edit(vt["paid"], "ZZZ,ZZ9.99-"))
            self.check()
            return
        self.ach_entry()

    def ach_entry(self) -> None:
        v, vt = self.v, self.vt
        amount = vt["paid"]           # cents: COMPUTE AE-AMOUNT = WS-V-PAID * 100
        trace = ODFI + f"{self.trace_seq % 10**7:07d}"
        self.trace_seq += 1
        self.ach.append("6" + ("32" if v.acct_type == "S" else "22") + v.routing[:8] + v.routing[8]
                        + v.account + unsigned(amount, 10)
                        + x("HL" + v.id + self.bus_date[2:8], 15)
                        + x(v.name.upper(), 22) + "  " + "0" + trace)
        self.entry_count += 1
        self.g["ach_count"] += 1
        self.entry_hash += int(v.routing[:8])
        self.ach_credit_total = (self.ach_credit_total + amount % 10**10) % 10**12
        self.g["ach_total"] = fit(self.g["ach_total"] + vt["paid"], 13)
        self.disposition = "PAID BY ACH  TRACE " + trace

    def check(self) -> None:
        vt = self.vt
        self.disposition = ("PAID BY CHECK NO. " + f"{self.check_no % 10**6:06d}" + "  AMOUNT "
                            + edit(vt["paid"], "***,**9.99"))
        self.check_no += 1
        self.g["chk_count"] += 1
        self.g["chk_total"] = fit(self.g["chk_total"] + vt["paid"], 13)

    def write_off(self) -> None:
        v, vt = self.v, self.vt
        vt["write_off"] = vt["payable"]
        self.g["written_off"] = fit(self.g["written_off"] + vt["payable"], 13)
        self.warn("W03", "VENUE CLOSED - BALANCE WRITTEN OFF", venue=v.id,
                  amount=edit(vt["payable"], "ZZZ,ZZ9.99-"))
        self.disposition = "FINAL SETTLEMENT - WRITTEN OFF " + edit(vt["payable"], "ZZZ,ZZ9.99")

    def bank_line(self) -> None:
        v = self.v
        if v.return_lines:
            self.stmt.write(x("    ACH RETURNS", 18) + edit(v.return_amt, "ZZZ,ZZ9.99CR")
                            + x("  BANK FEE", 13) + edit(v.bank_fee, "ZZZ,ZZ9.99-")
                            + x("   ADJUSTMENT", 16) + edit(v.return_amt - v.bank_fee, "ZZZ,ZZ9.99CR"), 1)
            self.line_ctr += 1

        if v.advance_lines:
            self.stmt.write(x("    MERCHANT ADVANCES", 24) + edit(v.advance, "ZZ,ZZZ,ZZ9.99-")
                            + x("    ACCEPTED", 15) + edit(v.advance_count, "ZZZZ9", 0), 1)
            self.line_ctr += 1

    def venue_summary(self) -> None:
        vt = self.vt
        if self.line_ctr + 5 + self.v.return_lines + self.v.advance_lines > self.BODY_LIMIT:
            self.new_page()
        self.stmt.write("    " + x("GROSS SALES", 14) + edit(vt["gross"], "ZZZ,ZZ9.99")
                        + "    " + x("REFUNDS", 10) + edit(vt["refunds"], "ZZZ,ZZ9.99")
                        + "    " + x("CHARGEBACKS", 12) + edit(vt["chgbk"], "ZZ,ZZ9.99")
                        + " (" + edit(vt["cb_count"], "Z9", 0) + ")", 2)
        self.stmt.write("    " + x("NET SALES", 14) + edit(vt["net"], "ZZZ,ZZ9.99-")
                        + "   " + x("FEES", 10) + edit(vt["fee"], "ZZ,ZZ9.99-")
                        + "    " + x("TICKET TAX", 12) + edit(vt["tax"], "ZZ,ZZ9.99-"), 1)
        self.stmt.write("    " + x("HOLDBACK", 14) + edit(vt["hold"], "ZZ,ZZ9.99")
                        + "     " + x("RELEASED", 10) + edit(vt["release"], "ZZZ,ZZ9.99", blank_when_zero=True)
                        + "    " + x("CARRIED IN", 12) + edit(vt["carry_in"], "ZZZ,ZZ9.99CR"), 1)
        self.bank_line()
        self.stmt.write("    " + x("PAYABLE", 14) + edit(vt["payable"], "$$$$,$$9.99CR")
                        + "   " + x(self.disposition, 60), 1)
        self.line_ctr += 5

    def gl_line(self, account: str, desc: str, amount: int) -> None:
        amount = fit(amount, 11)
        if amount == 0:
            return
        self.gl.write("D" + self.bus_date + account + self.v.id + overpunch(amount, 11) + x(desc, 24))
        self.gl_count += 1
        if amount > 0:
            self.gl_debits = (self.gl_debits + amount) % 10**13
        else:
            self.gl_credits = (self.gl_credits - amount) % 10**13

    def post_gl(self) -> None:
        vt = self.vt
        self.gl_line("101500", "TICKET SALES CLEARING", vt["net"])
        self.gl_line("410100", "SERVICE FEES", -vt["fee"])
        self.gl_line("215000", "TICKET TAX PAYABLE", -vt["tax"])
        self.gl_line("218000", "HOLDBACK RESERVE", -vt["hold"])
        self.gl_line("218000", "HOLDBACK RELEASED", vt["release"])
        self.gl_line("111600", "ACH RETURN SUSPENSE", self.v.return_amt)
        self.gl_line("410200", "BANK RETURN FEES", -self.v.bank_fee)
        self.gl_line("115400", "MERCHANT ADVANCES", self.v.advance)
        self.gl_line("205000", "VENUE PAYABLE", vt["carry_in"] - vt["payable"])
        if vt["paid"] != 0:
            self.gl_line("205000", "VENUE PAYOUT", vt["paid"])
            self.gl_line("101000", "OPERATING CASH", -vt["paid"])
        if vt["write_off"] != 0:
            self.gl_line("205000", "BALANCE WRITTEN OFF", vt["write_off"])
            self.gl_line("690000", "BAD DEBT EXPENSE", -vt["write_off"])

    # ---- venues with a carried balance and no activity --------------------

    def idle_venues(self) -> None:
        header = False
        for v in self.venues:
            if v.activity or not v.has_carry:
                continue
            if not header:
                header = True
                self.section = "VENUES WITHOUT ACTIVITY"
                self.new_page()
            self.v = v
            self.vt = dict(sold=0, cb_count=0, gross=0, refunds=0, chgbk=0, exch=0, net=0, tax=0,
                           fee=0, hold=0, hold_bal=0, release=0, carry_in=0, payable=0, paid=0,
                           carry_out=0, write_off=0)
            self.carry()
            self.disposition_()
            v.new_bal, v.new_hold = self.vt["carry_out"], self.vt["hold_bal"]
            if self.line_ctr + 4 + v.return_lines + v.advance_lines > self.BODY_LIMIT:
                self.new_page()
            self.venue_header(v)
            self.bank_line()
            vt = self.vt
            self.stmt.write("    " + x("CARRIED IN", 12) + edit(vt["carry_in"], "ZZZ,ZZ9.99CR")
                            + "    " + x("RELEASED", 10) + edit(vt["release"], "ZZZ,ZZ9.99", blank_when_zero=True)
                            + "    " + x("PAYABLE", 9) + edit(vt["payable"], "$$$$,$$9.99CR"), 1)
            self.stmt.write("    " + x(self.disposition, 60), 1)
            self.line_ctr += 2
            self.post_gl()
            self.g["release"] = fit(self.g["release"] + vt["release"], 13)
            self.g["carried"] = fit(self.g["carried"] + vt["carry_out"], 13)

    # ---- summary page -----------------------------------------------------

    def summary_page(self) -> None:
        g = self.g
        self.section = "SETTLEMENT SUMMARY"
        self.new_page()

        def line(label: str, value: str, value2: str = "", lines: int = 1) -> None:
            self.stmt.write("    " + x(label, 30) + x(value, 16) + "  " + x(value2, 16), lines)

        count = lambda n: edit(n, "ZZZ,ZZ9", 0)
        line("TRANSACTIONS READ", count(g["read"]), lines=2)
        line("TRANSACTIONS SETTLED", count(g["settled"]))
        line("TRANSACTIONS REJECTED", count(g["rejected"]))
        if self.withdrawals:
            line("TRANSACTIONS WITHDRAWN", count(self.withdrawals))
        line("KIOSK TRANSACTIONS", count(g["kiosk"]))
        line("VENUES SETTLED", count(g["venues"]))
        line("NET SALES", edit(g["net"], "ZZ,ZZZ,ZZ9.99-"))
        line("SERVICE FEES", edit(g["fees"], "ZZ,ZZZ,ZZ9.99-"))
        line("TICKET TAX", edit(g["tax"], "ZZ,ZZZ,ZZ9.99-"))
        line("HOLDBACK RESERVED", edit(g["hold"], "ZZ,ZZZ,ZZ9.99"))
        line("HOLDBACK RELEASED", edit(g["release"], "ZZ,ZZZ,ZZ9.99"))
        line("ACH CREDITS", count(g["ach_count"]), edit(g["ach_total"], "$$$,$$$,$$9.99"))
        line("CHECKS ISSUED", count(g["chk_count"]), edit(g["chk_total"], "$$$,$$$,$$9.99"))
        line("BALANCES CARRIED FORWARD", edit(g["carried"], "ZZ,ZZZ,ZZ9.99-"))
        line("BALANCES WRITTEN OFF", edit(g["written_off"], "ZZ,ZZZ,ZZ9.99"))
        line("ERRORS", count(self.errors))
        line("WARNINGS", count(self.warnings))
        mdy = self.eff_date[4:6] + self.eff_date[6:8] + self.eff_date[0:4]
        line("ACH EFFECTIVE DATE", edit(int(mdy), "99/99/9999", 0))
        if self.month_end:
            line("MONTH-END HOLDBACK RELEASE", "APPLIED")

    # ---- end of run -------------------------------------------------------

    def carry_forward(self) -> None:
        for v in self.venues:
            if v.dropped or not (v.activity or v.has_carry):
                continue
            if v.new_bal == 0 and v.new_hold == 0:
                continue
            self.carry_out.write(v.id + ("-" if v.new_bal < 0 else "+")
                                 + unsigned(v.new_bal, 9) + unsigned(v.new_hold, 9)
                                 + (self.bus_date if v.activity else v.carry_date))

    def close_ach(self) -> None:
        self.ach.append("8" + "220" + f"{self.entry_count:06d}" + unsigned(self.entry_hash, 10)
                        + "0" * 12 + unsigned(self.ach_credit_total, 12) + COMPANY_ID + " " * 19
                        + " " * 6 + ODFI + f"{int(self.run_no):07d}")
        records = len(self.ach) + 1
        blocks = -(-records // 10)
        self.ach.append("9" + f"{1:06d}" + f"{blocks:06d}" + f"{self.entry_count:08d}"
                        + unsigned(self.entry_hash, 10) + "0" * 12
                        + unsigned(self.ach_credit_total, 12) + " " * 39)
        self.ach.extend(["9" * 94] * (blocks * 10 - records))

    def terminate(self, out_dir: Path) -> None:
        self.gl.write("T" + self.bus_date + f"{self.gl_count:06d}" + unsigned(self.gl_debits, 13)
                      + unsigned(self.gl_credits, 13))
        self.excp.write("EXCEPTIONS " + edit(self.errors + self.warnings, "ZZZ9", 0) + "  ERRORS "
                        + edit(self.errors, "ZZZ9", 0) + "  WARNINGS "
                        + edit(self.warnings, "ZZZ9", 0))
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "STMT.RPT").write_bytes(self.stmt.text().encode("latin-1"))
        (out_dir / "PAYOUT.ACH").write_bytes("".join(self.ach).encode("latin-1"))
        (out_dir / "GLINTF.DAT").write_bytes(self.gl.text().encode("latin-1"))
        (out_dir / "CARRY.NEW").write_bytes(self.carry_out.text().encode("latin-1"))
        (out_dir / "EXCEPT.RPT").write_bytes(self.excp.text().encode("latin-1"))


def posted_day(directory, gates, owners):
    day = Settlement(directory)
    day.initialize()
    released = day.validate(None, gates, owners)
    day.settle(released)
    day.idle_venues()
    return {v.id: (v.payment + v.new_bal, v.new_hold) for v in day.venues}, slips.credits(day.ach, 0)


def liability(directory, late):
    data = json.loads((directory / "GATES.JSON").read_bytes())
    previous = Settlement(directory)
    previous.initialize()
    sales = previous.validate(None, {"batches": []}, {})
    owners = {s[4][1:]: s[1] for s in sales if s[4].startswith("T") and s[5] == "S"}
    final = {"batches": data["batches"] + late}
    actual, issued = posted_day(directory, data, owners)
    revised, _ = posted_day(directory, final, owners)
    changes = [[key, a - actual[key][0], b - actual[key][1]]
               for key, (a, b) in sorted(revised.items()) if (a, b) != actual[key]]
    return changes, ghost.solve(final), previous.bus_date, issued


def opening(directory, postings, date, carry_rows=None):
    run = Settlement(directory)
    run.initialize(postings, date, carry_rows)
    return run


def bank_credit(day):
    return sum(int(record[29:39]) for record in day.ach if record[0] == "6")


def show_credit(day, journal):
    sample = Txn(journal["records"][1][0].ljust(50))
    venue = day.venue_by_id[sample.venue]
    venue.activity = True
    day.idle_venues()
    offset = bank_credit(day)
    day.v = venue
    day.show_date = sample.show_date
    rate = day.tax_rate(1)
    tickets = 2 * len(journal["blocks"])
    day.vt = dict(sold=tickets, refunds=0, cb_count=0)
    def price(gross):
        if venue.pay_method == "K" or venue.routing == "000000000":
            return offset
        day.vt["net"] = gross
        day.fees()
        tax = fit(round_div(gross * rate, 100000), 9)
        remainder = gross - tax - day.vt["fee"]
        hold = fit(trunc_div(remainder * venue.hold_pct, 1000), 11, signed=False) if gross else 0
        released = venue.carry_hold + hold if day.month_end else 0
        payable = remainder - hold + venue.carry_bal + released
        return offset + (payable if payable >= venue.min_payout and payable > 0 else 0)
    return price


def closed_histories(journal):
    import recovery
    menus = [recovery._words(block, journal) for block in journal["blocks"]]
    seal = len(journal["owners"]) - 1

    def histories(i, balance, sequence, damage):
        if i == len(menus):
            if balance == journal["target"]:
                yield damage, sequence
            return
        for word in menus[i]:
            if word.lowest <= balance <= word.highest:
                yield from histories(i + 1, balance + word.amount, sequence + word.sequence + (seal,),
                                     damage + word.damage)

    return sorted(histories(0, 0, (), 0))


def closed_day(directory, recovered, gates, report, owners):
    day = Settlement(directory)
    day.initialize()
    day.settle(day.validate(recovered, gates, owners, report))
    day.idle_venues()
    return day


def seal_matches(day, carry, seal):
    if day.g["chk_count"]:
        return False
    ach = sorted([row[41:46], int(row[29:39])] for row in day.ach if row.startswith("6"))
    return (ach == seal["ach"] and sum(int(row[5:15]) for row in carry) == seal["cash"]
            and sum(int(row[15:24]) for row in carry) == seal["reserve"])


def finance(directory, journal, gates, report, request, original, revised, carry):
    liabilities = {v.id: (v.payment + v.new_bal, v.new_hold) for v in original.venues}
    postings = []
    for v in sorted(revised.venues, key=lambda v: v.id):
        a, b = liabilities[v.id]
        delta, holds = v.payment + v.new_bal - a, v.new_hold - b
        if delta or holds:
            postings.append([v.id, delta, holds])
    evidence = slips.Evidence(request, slips.credits(original.ach, 0))
    date = original.bus_date

    def settle_word(choice):
        day = opening(directory, postings, date, carry)
        day.settle(day.validate((journal, {"choice": choice}), gates, gate_report=report))
        day.idle_venues()
        return day

    if request["bulk"]:
        day = opening(directory, postings, date, carry)
        subtotal = show_credit(day, journal)
        price = evidence.bulk(subtotal, day.ach, day.v.routing)
    else:
        price = lambda choice: evidence.price(settle_word(choice).ach)
    return postings, evidence, settle_word, price


def joint_settlement(directory, request):
    import joint
    closed = directory / "CLOSED"
    past = json.loads((closed / "RECOVERY.JSON").read_bytes())
    journal = json.loads((directory / "RECOVERY.JSON").read_bytes())
    batches = json.loads((closed / "GATES.JSON").read_bytes())
    amended = {"batches": batches["batches"] + request["late"]}
    gates = json.loads((directory / "GATES.JSON").read_bytes())
    before, after, report = map(ghost.solve, (batches, amended, gates))
    scenarios = {}
    candidates = []
    for damage, sequence in closed_histories(past):
        if candidates and damage > candidates[0][1]:
            break
        recovered = past, {"choice": sequence}
        previous = Settlement(closed)
        previous.initialize()
        sales = previous.validate(recovered, {"batches": []}, {})
        owners = {s[4][1:]: s[1] for s in sales if s[4].startswith("T") and s[5] == "S"}
        original = closed_day(closed, recovered, batches, before, owners)
        original.carry_forward()
        carry = original.carry_out.text().splitlines()
        if not seal_matches(original, carry, request["sealed"]):
            continue
        revised = closed_day(closed, recovered, amended, after, owners)
        scenario = finance(directory, journal, gates, report, request, original, revised, carry)
        scenarios[sequence] = scenario
        candidates.append((sequence, damage, scenario[3]))

    prior, findings, count = joint.solve(past, journal, candidates, request["bulk"])
    postings, evidence, settle_word, price = scenarios[tuple(prior["choice"])]
    winner = settle_word(findings["choice"])
    winner.findings = findings
    credit = bank_credit(winner)
    statement = dict(postings=postings, closed=after, closed_recovery=prior,
                     gap=abs(credit-request["bank"]), histories=count, credit=credit)
    if "windows" in request:
        statement["window_errors"] = list(evidence.profile(slips.credits(winner.ach, 1)))
    return winner, statement


def paired(directory, request):
    if "closes" in request:
        from rolling import roll
        return roll(directory, request)
    if "sealed" in request:
        return joint_settlement(directory, request)
    postings, closed, date, issued = liability(directory / "CLOSED", request["late"])
    journal = json.loads((directory / "RECOVERY.JSON").read_bytes())
    gates = json.loads((directory / "GATES.JSON").read_bytes())

    def settle_word(choice):
        day = opening(directory, postings, date)
        day.settle(day.validate((journal, {"choice": choice}), gates))
        day.idle_venues()
        return day

    evidence = slips.Evidence(request, issued)
    if request["bulk"]:
        day = opening(directory, postings, date)
        subtotal = show_credit(day, journal)
        price = evidence.bulk(subtotal, day.ach, day.v.routing)
    else:
        price = lambda choice: evidence.price(settle_word(choice).ach)
    findings, distance, count = bank.solve(journal, 0, price, request["bulk"])
    winner = settle_word(findings["choice"])
    winner.findings = findings
    credit = bank_credit(winner)
    if evidence.price(winner.ach) != distance:
        raise ValueError("inconsistent settlement evidence")
    statement = dict(postings=postings, closed=closed, gap=abs(credit-request["bank"]),
                     histories=count, credit=credit)
    if "windows" in request:
        statement["window_errors"] = list(evidence.profile(slips.credits(winner.ach, 1)))
    return winner, statement


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: settle.py INPUT_DIR OUTPUT_DIR", file=sys.stderr)
        return 2
    if argv[1] == "gates":
        response = ghost.live(Path(argv[2]), json.load(sys.stdin))
        print(json.dumps(response, separators=(",", ":")), flush=True)
        return 0
    directory, out = map(Path, argv[1:])
    proof = directory / "RECONCILE.JSON"
    if proof.is_file():
        run, statement = paired(directory, json.loads(proof.read_bytes()))
        (out / "RECONCILE.JSON").write_text(
            json.dumps(statement, separators=(",", ":")) + "\n", encoding="utf-8")
    else:
        run = Settlement(directory)
        run.initialize()
        records = run.validate()
        run.settle(records)
        run.idle_venues()
    run.summary_page()
    run.carry_forward()
    run.close_ach()
    run.terminate(Path(argv[2]))
    (Path(argv[2]) / "RECOVERY.JSON").write_text(
        json.dumps(run.findings, separators=(",", ":")) + "\n", encoding="utf-8")
    (Path(argv[2]) / "GATES.JSON").write_text(
        json.dumps(run.gates, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"SETTLE: BUSINESS DATE {run.bus_date} COMPLETE")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

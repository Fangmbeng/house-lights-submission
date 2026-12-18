"""The SETTLE accounting pass, with amounts represented in integer cents."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from itertools import groupby


def fixed(text, width):
    return text[:width].ljust(width)


def digits(number, width):
    return f"{abs(number) % 10**width:0{width}d}"


def bounded(number, width):
    return (-1 if number < 0 else 1) * (abs(number) % 10**width)


def truncate(number, denominator):
    return (-1 if number < 0 else 1) * (abs(number) // denominator)


def rounded(number, denominator):
    return (-1 if number < 0 else 1) * ((abs(number) + denominator // 2) // denominator)


def packed(raw):
    value = raw.hex()
    return int(value[:-1]) * (-1 if value[-1] == "d" else 1)


def picture(value, mask, blank=False, show_overflow=False):
    """Apply the numeric editing used by the report and printed bank stubs."""
    value_width = sum(ch in "Z9*$" for ch in mask) - ("$" in mask)
    displayed = bounded(value, value_width + (0 if "." in mask else 2))
    if show_overflow:
        value = bounded(value, value_width + 1)
    else:
        value = displayed
    suffix = ""
    for mark in ("CR", "DB", "-"):
        if mask.endswith(mark):
            mask = mask[:-len(mark)]
            suffix = mark if value < 0 else " " * len(mark)
            break
    if not value and blank:
        return " " * (len(mask) + len(suffix))
    prefix = ""
    if mask.startswith("+"):
        prefix = "-" if value < 0 else "+"
        mask = mask[1:]
    whole, dot, fraction = mask.partition(".")
    value_abs = abs(value)
    whole_value, cents = divmod(value_abs, 100)
    dollar = "$" in whole
    count = sum(ch != "," for ch in whole) - dollar
    raw = digits(whole_value, count)
    if dollar:
        whole = whole[1:]
    result = []
    index = 0
    significant = show_overflow and whole_value >= 10**count
    for ch in whole:
        if ch == ",":
            result.append("," if significant else ("*" if "*" in whole else " "))
            continue
        digit = raw[index]
        index += 1
        significant |= digit != "0" or ch == "9"
        result.append(digit if significant else ("*" if ch == "*" else " "))
    edited = "".join(result)
    if dollar:
        edited = ("$" + edited.lstrip()).rjust(len(whole) + 1)
    return prefix + edited + dot + f"{cents:02d}"[:len(fraction)] + suffix


def count(number, width=4):
    return str(number % 10**width).rjust(width)


def edit_count(number):
    return picture(number * 100, "ZZZ,ZZ9")


def mdy(day, short=False):
    return f"{day[4:6]}/{day[6:8]}/{day[2:4] if short else day[:4]}"


@lru_cache(maxsize=4096)
def valid_date(text):
    try:
        day = date(int(text[:4]), int(text[4:6]), int(text[6:8]))
        return day.year >= 1601
    except ValueError:
        return False


def lines(raw):
    return raw.removesuffix("\n").split("\n") if raw else []


def chunks(raw, width):
    return (raw[i:i + width] for i in range(0, len(raw), width))


def advice_stub(venue, ref, form, amount, basis):
    bank, slot, rev = ref[0], ref[1:3], ref[3:]
    ticket = f"{bank}/{slot}/{rev}"
    short_slot, short_rev = count(int(slot), 2), count(int(rev), 3)
    if form == "A":
        fields = f"{venue}/{ticket}", picture(amount, "$$$,$$9.99CR", show_overflow=True), picture(basis, "$$$,$$$,$$9.99", show_overflow=True)
    elif form == "B":
        fields = (f"{venue}-{bank}{short_slot}-{short_rev}", picture(amount, "***,**9.99DB"),
                  picture(basis, "ZZZ,ZZ9.99-", True))
    elif form == "C":
        fields = f"{ticket} {venue}", picture(amount, "+ZZZ,ZZ9.99", show_overflow=True), picture(basis, "ZZZ,ZZZ,ZZ9.9-")
    else:
        magnitude = abs(basis) // 100 * (-1 if basis < 0 else 1)
        fields = (f"{bank}:{short_slot}:{short_rev} {venue}", picture(amount, "ZZZ,ZZ9.99-", True),
                  picture(magnitude * 100, "***,***,**9DB"))
    return "".join(fixed(field, 14) for field in fields)


MESSAGES = {
    "E01": "NON-NUMERIC FIELD", "E02": "UNKNOWN VENUE",
    "E03": "INVALID TRANSACTION TYPE", "E04": "DUPLICATE TRANSACTION ID",
    "E05": "AMOUNT SIGN INVALID FOR TYPE", "E06": "INVALID SHOW DATE OR TIME",
    "E07": "SALE FOR A PAST SHOW", "E08": "SALE AT A CLOSED VENUE",
    "W01": "CHARGEBACK OVER 500.00 - REVIEW", "W02": "NEGATIVE BALANCE CARRIED",
    "W03": "VENUE CLOSED - BALANCE WRITTEN OFF", "W04": "BELOW MINIMUM PAYOUT - CARRIED",
    "W05": "NO TAX RATE FOR SHOW DATE", "W06": "CARRIED BALANCE - UNKNOWN VENUE",
    "W07": "ROUTING NO. INVALID - CHECK SENT", "W08": "FEE PLAN NOT ON FILE - NO FEES",
    "W09": "ACH RETURN - UNKNOWN VENUE", "W10": "ACH RETURN - STALE SEQUENCE",
    "W11": "ACH RETURN - ZERO PRINCIPAL", "W12": "ACH RETURN - NO OPEN ITEM",
    "W13": "ACH RETURN - ITEM CONFLICT", "W14": "ACH RETURN - REVERSAL LIMITED",
    "W15": "ACH RETURN - FEE ADJUSTMENT", "W16": "FOREIGN TENDER - RATE ADJUSTMENT",
    "W17": "REVISION - NO VALID TICKET", "W18": "REVISION - AFTER CUTOFF",
    "W19": "REVISION - INELIGIBLE TYPE", "W20": "REVISION - STALE VERSION",
    "W21": "REVISION - WRONG OWNER", "W22": "REVISION - INVALID ACTION",
    "W23": "REVISION - UNKNOWN VENUE", "W24": "REVISION - VENUE CLOSED",
    "W25": "REVISION - INVALID TOTALS", "W26": "ADVANCE - UNKNOWN VENUE",
    "W27": "ADVANCE - STALE ADVICE", "W28": "ADVANCE - VENUE CONFLICT",
    "W29": "ADVANCE - STUB MISMATCH",
}
HOLIDAYS = {
    "20261126", "20261225", "20270101", "20270118", "20270215", "20270531",
    "20270705", "20270906", "20271011", "20271111", "20271125", "20271224",
}
REGIONS = dict(NE="NORTHEAST", MA="MID-ATLANTIC", SE="SOUTHEAST",
               MW="MIDWEST", SW="SOUTHWEST", PC="PACIFIC")


@dataclass
class Venue:
    name: str
    region: str
    plan: str
    juris: str
    status: str
    hold: int
    minimum: int
    method: str
    routing: str
    account: str
    account_type: str

    @property
    def ach(self):
        return (self.method != "K" and self.routing != "000000000"
                and sum(int(digit) * weight for digit, weight in
                        zip(self.routing, (3, 7, 1) * 3)) % 10 == 0)


class Night:
    def __init__(self, directory):
        def read(name):
            return (directory / name).read_text(encoding="ascii")

        ctl = read("CONTROL.DAT")
        self.date = ctl[:8]
        self.run, self.cutoff, self.mod = ctl[8:12], ctl[12:16], ctl[16]
        self.check, self.trace = int(ctl[17:23]), int(ctl[23:30])
        day = date.fromisoformat(self.date)
        later = day + timedelta(days=1)
        self.month_end = later.month != day.month
        while later.weekday() >= 5 or later.strftime("%Y%m%d") in HOLIDAYS:
            later += timedelta(days=1)
        self.effective = f"{later:%Y%m%d}"
        self.venues = {}
        for row in lines(read("VENUES.DAT")):
            self.venues[row[:5]] = Venue(row[5:35], row[35:38], row[38:42], row[42:46],
                                         row[46], int(row[47:50]), int(row[50:56]),
                                         row[56], row[57:66], fixed(row[66:83], 17),
                                         row[83:84])
        self.fees = {}
        for row in lines(read("FEEPLAN.DAT")):
            self.fees[row[:4]] = (int(row[4:7]), [
                (int(row[i:i + 9]), int(row[i + 9:i + 13]))
                for i in range(8, 8 + int(row[7]) * 13, 13)],
                int(row[47:54]), int(row[54:59]), int(row[59:63]), int(row[63:67]))
        self.taxes = defaultdict(dict)
        for row in lines(read("TAXRATE.DAT")):
            century = "20" if row[4:6] < "50" else "19"
            self.taxes[row[:4]].setdefault(century + row[4:10], int(row[10:15]))
        self.carry = {row[:5]: (int(row[5:15]), int(row[15:24]), row[24:32])
                      for row in lines(read("CARRY.DAT"))}
        self.intact = [piece.ljust(50) for line in lines(read("TRANS.DAT"))
                       for piece in (chunks(line, 50) if line else [""])]
        self.advice = lines(read("ADVICE.DAT"))
        self.returns = list(chunks((directory / "RETURNS.DAT").read_bytes(), 28))
        self.revisions = sorted(chunks((directory / "ADJUST.DAT").read_bytes(), 36),
                                key=lambda row: row[:10])

    def tax(self, venue, day, net):
        rates = self.taxes.get(venue.juris, {})
        effective = max((key for key in rates if key <= day), default=None)
        return rounded(net * rates.get(effective, 0), 100000), effective is not None

    def fee(self, venue, sold, net, refunds, cb_count):
        if venue.plan not in self.fees:
            return 0
        ticket, tiers, cap, floor, refund_rate, cb_fee = self.fees[venue.plan]
        fee = sold * ticket
        if net > 0:
            rate = next((rate for limit, rate in tiers if net < limit), tiers[-1][1])
            fee = bounded(fee + net * rate // 10000, 11)
        if cap:
            fee = min(fee, cap)
        if sold:
            fee = max(fee, floor)
        return bounded(fee - truncate(refunds * refund_rate, 10000) + cb_count * cb_fee, 11)

    def disposition(self, venue, cash, reserve, net=0, fee=0, tax=0, banking=0):
        hold = ((truncate((net - fee - tax) * venue.hold, 1000) if net > 0 else 0))
        hold = abs(hold) % 10**11
        reserve = (reserve + hold) % 10**11
        release = 0
        if venue.status == "C" or (self.month_end and venue.status == "A"):
            release, reserve = reserve, 0
        payable = bounded(net - fee - tax - hold + cash + release + banking, 11)
        paid = carried = written = 0
        if venue.status == "C":
            paid, written = max(0, payable), min(0, payable)
            carried = written
        elif venue.status != "S" and payable > 0 and payable >= venue.minimum:
            paid = payable
        else:
            carried = payable
        return hold, release, reserve, payable, paid, carried, written

    def settle(self, recovered, desk, carry=None, patches=(), closed=False, report=False):
        run = Settlement(self, self.carry if carry is None else carry, patches, report)
        run.validate(recovered, desk, closed)
        run.process()
        return run


class Settlement:
    def __init__(self, night, carry, patches, report):
        self.night = night
        self.date = night.date
        self.report = report
        self.totals = defaultdict(int)
        self.carry = {}
        self.negative_carry = set()
        self.paid = {}
        self.ach = {}
        self.exceptions = [f"SETTLEMENT EXCEPTIONS  BUSINESS DATE {self.date}"]
        self.statement = []
        self.ledger = []
        self.entries = []
        self.opening = {}
        for venue, row in carry.items():
            if venue in night.venues:
                self.opening[venue] = row
            else:
                self.warn("W06", venue=venue, amount=row[0])
        self.returns = defaultdict(lambda: [0, 0])
        self.advances = defaultdict(lambda: [0, 0])
        self.page = self.line = 0
        self.section = ""
        self.load_returns(patches)
        self.load_advances()

    def warn(self, code, ident="", venue="", amount=""):
        if not self.report:
            return
        self.totals["errors" if code.startswith("E") else "warnings"] += 1
        if isinstance(amount, int):
            amount = picture(amount, "ZZZ,ZZ9.99-")
        self.exceptions.append(f"{code} {fixed(ident, 10)} {fixed(venue, 5)} "
                               f"{fixed(MESSAGES[code], 32)} {amount}".rstrip())

    def load_returns(self, patches):
        items = {}
        residue = defaultdict(int)
        patches = dict(patches)
        for index, raw in enumerate(self.night.returns):
            venue = patches.get(index, raw[:5].decode("ascii"))
            bank, slot, trace = raw[5:6], raw[6:8], raw[8:18].decode("ascii")
            seq, principal, rate = packed(raw[18:20]), packed(raw[20:25]), packed(raw[25:28])
            key = bank, slot
            last, owner, item_trace, opened, item_rate = items.get(key, (0, "", "", 0, 0))
            if venue not in self.night.venues:
                code = "W09"
            elif seq <= last:
                code = "W10"
            elif not principal:
                code = "W11"
            elif not opened and principal < 0:
                code = "W12"
            elif opened and (owner, item_trace) != (venue, trace):
                code = "W13"
            else:
                code = None
            if code:
                self.warn(code, trace, venue, principal)
                continue
            if not opened:
                item_rate = rate
            applied = max(principal, -opened)
            if applied != principal:
                self.warn("W14", trace, venue, applied)
            accrual = bounded(applied * item_rate + residue[bank], 15)
            fee = rounded(accrual, 100000)
            if applied > 0 and rate != item_rate:
                quoted = rounded(applied * rate + residue[bank], 100000)
                self.warn("W15", trace, venue, fee - quoted)
            residue[bank] = accrual - fee * 100000
            items[key] = seq, venue, trace, opened + applied, item_rate
            self.returns[venue][0] = bounded(self.returns[venue][0] + applied, 11)
            self.returns[venue][1] = bounded(self.returns[venue][1] + fee, 11)
            self.opening.setdefault(venue, (0, 0, self.date))

    def load_advances(self):
        slots = {}
        for row in self.night.advice:
            venue, ref, form = row[:5], row[5:11], row[11]
            principal, basis = int(row[12:22]), int(row[22:34])
            key, rev = ref[:3], int(ref[3:])
            last, owner, previous = slots.get(key, (0, "", 0))
            if venue not in self.night.venues:
                code = "W26"
            elif rev <= last:
                code = "W27"
            elif last and venue != owner:
                code = "W28"
            elif row[34:] != advice_stub(venue, ref, form, principal, basis):
                code = "W29"
            else:
                slots[key] = rev, venue, principal
                self.advances[venue][0] = bounded(self.advances[venue][0] + principal - previous, 11)
                self.advances[venue][1] += 1
                self.opening.setdefault(venue, (0, 0, self.date))
                continue
            self.warn(code, ref, venue, principal)

    def transactions(self, rows, revisions, fractions, previous=" " * 10):
        index = 0
        result = []
        venues = self.night.venues
        for row in rows:
            ident, venue, day, time = row[:10], row[10:15], row[15:23], row[23:27]
            kind, quantity, amount, channel = row[27], row[28:31], row[31:41], row[41:43]
            while index < len(revisions) and revisions[index][0] < ident:
                key, owner, _, _, _, _, _, _, delta = revisions[index]
                self.warn("W17", key, owner, delta)
                index += 1
            self.totals["read"] += 1
            code = None
            if ident == previous:
                code = "E04"
            elif not (amount[0] in "+-" and amount[1:].isdigit()
                      and quantity.isdigit() and day.isdigit() and time.isdigit()):
                code = "E01"
            elif venue not in venues:
                code = "E02"
            elif kind not in "SRCKX":
                code = "E03"
            else:
                qty, value = int(quantity), int(amount)
                if ((kind == "S" and value < 0) or (kind in "RC" and value > 0)
                        or (kind == "K" and value)):
                    code = "E05"
                elif not valid_date(day) or time > "2359":
                    code = "E06"
                elif kind == "S" and day < self.date:
                    code = "E07"
                elif kind == "S" and venues[venue].status == "C":
                    code = "E08"
            previous = ident
            if code:
                self.warn(code, ident, venue, amount)
                self.totals["rejected"] += 1
                continue
            void, version = False, 0
            while index < len(revisions) and revisions[index][0] == ident:
                _, owner, dest, action, rev, prev, received, diff_qty, diff_amt = revisions[index]
                index += 1
                code = None
                if received > self.night.cutoff:
                    code = "W18"
                elif kind not in "SR":
                    code = "W19"
                elif prev != version or rev <= version:
                    code = "W20"
                elif owner != venue:
                    code = "W21"
                elif (void != (action == "R") or
                      (action == "W" and (dest != owner or diff_qty or diff_amt))):
                    code = "W22"
                elif action == "W":
                    void, version = True, rev
                    continue
                elif dest not in venues:
                    code = "W23"
                elif kind == "S" and venues[dest].status == "C":
                    code = "W24"
                else:
                    new_qty = diff_qty + (qty if action == "A" else 0)
                    new_amt = diff_amt + (value if action == "A" else 0)
                    if (not 1 <= new_qty <= 999 or abs(new_amt) > 999999999
                            or (kind == "S" and new_amt < 0) or (kind == "R" and new_amt > 0)):
                        code = "W25"
                    else:
                        qty, value, venue, version, void = new_qty, new_amt, dest, rev, False
                if code:
                    self.warn(code, ident, owner, diff_amt)
            if void:
                self.totals["withdrawn"] += 1
                continue
            if value and row[43:] != " " * 7:
                desk, rate = int(row[43:45]), int(row[45:50])
                local = (value * rate if desk < 50 else truncate(value * 10**8, rate))
                local = bounded(local, 15)
                tender = rounded(local, 10000)
                local = bounded(local + fractions[desk], 15)
                value = rounded(local, 10000)
                fractions[desk] = local - value * 10000
                if value != tender:
                    self.warn("W16", ident, venue, bounded(value, 9))
                value = bounded(value, 9)
            result.append((venues[venue].region, venue, day, time, ident, kind, qty, value, channel))
        for key, owner, _, _, _, _, _, _, delta in revisions[index:]:
            self.warn("W17", key, owner, delta)
        return result

    def validate(self, recovered, desk, closed):
        n = self.night
        revisions = [(row[:10].decode(), row[10:15].decode(), row[15:20].decode(),
                      chr(row[20]), packed(row[21:23]), packed(row[23:25]),
                      row[25:29].decode(), packed(row[29:31]), packed(row[31:36]))
                     for row in n.revisions]
        base = n.intact + [row.ljust(50) for row in recovered]
        owners = {}
        if closed and desk.snapshot()["refunds"]:
            preview = Settlement.__new__(Settlement)
            preview.night, preview.date, preview.report = n, self.date, False
            preview.totals = defaultdict(int)
            for _, venue, _, _, ident, kind, *_ in preview.transactions(
                    sorted(base, key=lambda row: row[:10]), revisions, defaultdict(int)):
                if kind == "S" and ident.startswith("T"):
                    owners[ident] = venue
        base.extend(row.ljust(50) for row in desk.refund_rows(self.date, owners))
        self.tickets = self.transactions(sorted(base, key=lambda row: row[:10]),
                                         revisions, defaultdict(int))
        self.tickets.sort(key=lambda ticket: ticket[:4])

    def print_line(self, text, spacing=1):
        if self.report:
            self.statement.append("\n" * (spacing - 1) + text.rstrip() + "\n")
        self.line += spacing

    def new_page(self):
        self.page += 1
        if self.report:
            if self.statement:
                self.statement[-1] = self.statement[-1].removesuffix("\n")
            self.print_line("\f" + fixed("HOUSE LIGHTS BOX OFFICE", 24) + " " * 30
                            + fixed("NIGHTLY VENUE SETTLEMENT", 24) + " " * 42
                            + "PAGE " + count(self.page))
            self.print_line(f"BUSINESS DATE {mdy(self.date)}      RUN {self.night.run}"
                            f"      {self.section}")
            self.print_line("  SHOW DATE TIME   SOLD COMP  REF       GROSS    REFUNDS"
                            "  CHARGEBKS    NET SALES       TAX  ISSUED", 2)
            self.print_line("  " + "-" * 96)
        self.line = 5

    def venue_header(self, key, venue):
        status = {"A": "ACTIVE", "S": "SUSPENDED", "C": "CLOSED"}.get(venue.status, venue.status)
        self.print_line(f"VENUE {key}  {venue.name}  PLAN {venue.plan}  JURIS {venue.juris}"
                        f"  STATUS {status}", 2)

    def process(self):
        totals = self.totals
        n = self.night
        totals["settled"] = len(self.tickets)
        activity = set()
        for region, region_rows in groupby(self.tickets, key=lambda row: row[0]):
            self.section = f"REGION {region}{REGIONS.get(region.rstrip(), 'UNKNOWN')}"
            self.new_page()
            region_totals = defaultdict(int)
            for key, venue_rows in groupby(region_rows, key=lambda row: row[1]):
                activity.add(key)
                venue = n.venues[key]
                if self.line + 3 > 56:
                    self.new_page()
                if self.report:
                    self.venue_header(key, venue)
                vt = defaultdict(int)
                for (day, time), show_rows in groupby(venue_rows, key=lambda row: row[2:4]):
                    sold = comp = ref = issued = cb_count = kiosk = 0
                    gross = refunds = cb = exchange = 0
                    for _, _, _, _, ident, kind, qty, value, channel in show_rows:
                        if kind == "S":
                            sold = (sold + qty) % 100000
                            gross = bounded(gross + value, 11)
                        elif kind == "K":
                            comp = (comp + qty) % 100000
                        elif kind == "R":
                            ref = (ref + qty) % 100000
                            refunds = bounded(refunds + value, 11)
                        elif kind == "C":
                            cb = bounded(cb + value, 11)
                            cb_count = (cb_count + 1) % 1000
                            if value < -50000:
                                self.warn("W01", ident, key, value)
                        else:
                            exchange = bounded(exchange + value, 11)
                        if ((kind in "SK" or (kind == "X" and channel == "KS"))
                                and (channel != "KS" or value != 0)):
                            issued = (issued + qty) % 100000
                            if channel == "KS":
                                kiosk = (kiosk + 1) % 100000
                    net = bounded(gross + refunds + cb + exchange, 11)
                    tax, found = n.tax(venue, day, net)
                    tax = bounded(tax, 9)
                    if net and not found:
                        self.warn("W05", day, key, net)
                    if self.report:
                        if self.line >= 56:
                            self.new_page()
                        self.print_line(
                            f"  {mdy(day, True)} {time[:2]}:{time[2:]}  {count(sold)} {count(comp)} "
                            f"{count(ref)}  {picture(gross, 'ZZZ,ZZ9.99')}  "
                            f"{picture(refunds, 'ZZ,ZZ9.99', True)}  "
                            f"{picture(cb, 'ZZ,ZZ9.99', True)}  "
                            f"{picture(net, 'ZZZ,ZZ9.99-')}  {picture(tax, 'Z,ZZ9.99-')}  "
                            f"{count(issued, 5)}")
                    for name, value, width in (
                        ("sold", sold, 7), ("cb_count", cb_count, 5), ("gross", gross, 11),
                        ("refunds", refunds, 11), ("cb", cb, 11), ("exchange", exchange, 11),
                        ("tax", tax, 11),
                    ):
                        vt[name] = bounded(vt[name] + value, width)
                    totals["kiosk"] += kiosk
                net = bounded(vt["gross"] + vt["refunds"] + vt["cb"] + vt["exchange"], 11)
                vt["net"] = net
                vt["fee"] = n.fee(venue, vt["sold"], net, vt["refunds"], vt["cb_count"])
                if venue.plan not in n.fees:
                    self.warn("W08", venue=key)
                payment = self.finish_venue(key, venue, vt, True)
                for target in (totals, region_totals):
                    target["venues"] += 1
                    for field in ("net", "fee", "tax"):
                        target[field] += vt[field]
                region_totals["paid"] += payment
            if self.report:
                if self.line + 2 > 56:
                    self.new_page()
                rt = region_totals
                self.print_line(f"  REGION {region} TOTALS VENUES {count(rt['venues'], 3)}"
                                f"  NET SALES {picture(rt['net'], 'Z,ZZZ,ZZ9.99-')}"
                                f"  FEES {picture(rt['fee'], 'ZZZ,ZZ9.99-')}"
                                f"  TAX {picture(rt['tax'], 'ZZZ,ZZ9.99-')}"
                                f"  PAID {picture(rt['paid'], '$$,$$$,$$9.99')}", 2)
        first = True
        for key, venue in n.venues.items():
            if key not in activity and key in self.opening:
                if first:
                    self.section = "VENUES WITHOUT ACTIVITY"
                    self.new_page()
                    first = False
                self.finish_venue(key, venue, defaultdict(int), False)
        if self.report:
            self.summary()

    def finish_venue(self, key, venue, vt, activity):
        n, t = self.night, self.totals
        cash, reserve, last = self.opening.get(key, (0, 0, self.date))
        principal, bank_fee = self.returns.get(key, (0, 0))
        advance, accepted = self.advances.get(key, (0, 0))
        hold, release, reserve, payable, paid, carried, written = n.disposition(
            venue, cash, reserve, vt["net"], vt["fee"], vt["tax"], principal - bank_fee + advance)
        if paid:
            self.paid[key] = paid
            if venue.ach:
                self.ach[key] = venue.routing, paid % 10**10
            else:
                t["check_count"] += 1
                t["check_total"] += paid
        if venue.status != "C" and (carried or reserve):
            self.carry[key] = bounded(carried, 9), reserve % 10**9, self.date if activity else last
            if carried < 0:
                self.negative_carry.add(key)
        if not self.report:
            return paid
        disposition = "PAYMENT SUSPENDED - CARRIED FORWARD" if venue.status == "S" else ""
        shown = picture(payable, "ZZZ,ZZ9.99")
        if paid and venue.ach:
            trace = "99900000" + digits(n.trace + len(self.entries), 7)
            self.entries.append(f"6{'32' if venue.account_type == 'S' else '22'}"
                                f"{venue.routing}{venue.account}{digits(paid, 10)}"
                                f"HL{key}{self.date[2:]}  {fixed(venue.name.upper(), 22)}  0{trace}")
            disposition = f"PAID BY ACH  TRACE {trace}"
        elif paid:
            if venue.method != "K" and venue.routing != "000000000":
                self.warn("W07", venue=key, amount=paid)
            number = digits(n.check + t["check_count"] - 1, 6)
            disposition = f"PAID BY CHECK NO. {number}  AMOUNT {picture(paid, '***,**9.99')}"
        elif written:
            self.warn("W03", venue=key, amount=written)
            disposition = "FINAL SETTLEMENT - WRITTEN OFF " + shown
            self.warn("W02", venue=key, amount=written)
        elif carried < 0:
            self.warn("W02", venue=key, amount=carried)
            disposition = disposition or "OWED BY VENUE - CARRIED FORWARD " + shown
        elif carried > 0 and venue.status == "A":
            self.warn("W04", venue=key, amount=carried)
            disposition = "BELOW MINIMUM - CARRIED FORWARD " + shown
        if self.line + (5 if activity else 4) + (key in self.returns) + (key in self.advances) > 56:
            self.new_page()
        money = "ZZZ,ZZ9.99"
        if activity:
            self.print_line(f"    GROSS SALES   {picture(vt['gross'], money)}"
                            f"    REFUNDS   {picture(vt['refunds'], money)}"
                            f"    CHARGEBACKS {picture(vt['cb'], 'ZZ,ZZ9.99')} ({count(vt['cb_count'], 2)})", 2)
            self.print_line(f"    NET SALES     {picture(vt['net'], money + '-')}"
                            f"   FEES      {picture(vt['fee'], 'ZZ,ZZ9.99-')}"
                            f"    TICKET TAX  {picture(vt['tax'], 'ZZ,ZZ9.99-')}")
            self.print_line(f"    HOLDBACK      {picture(hold, 'ZZ,ZZ9.99')}"
                            f"     RELEASED  {picture(release, money, True)}"
                            f"    CARRIED IN  {picture(cash, money + 'CR')}")
        else:
            self.venue_header(key, venue)
        if key in self.returns:
            self.print_line(f"    ACH RETURNS   {picture(principal, money + 'CR')}"
                            f"  BANK FEE   {picture(bank_fee, money + '-')}"
                            f"   ADJUSTMENT   {picture(principal - bank_fee, money + 'CR')}")
        if key in self.advances:
            self.print_line(f"    MERCHANT ADVANCES   {picture(advance, 'ZZ,ZZZ,ZZ9.99-')}"
                            f"    ACCEPTED   {count(accepted, 5)}")
        payable_text = picture(payable, "$$$$,$$9.99CR")
        if activity:
            self.print_line(f"    PAYABLE       {payable_text}   {disposition}")
        else:
            self.print_line(f"    CARRIED IN  {picture(cash, money + 'CR')}"
                            f"    RELEASED  {picture(release, money, True)}"
                            f"    PAYABLE  {payable_text}")
            self.print_line("    " + disposition)
        t["hold"] += hold
        t["release"] += release
        t["carried"] += carried
        t["written"] += written
        for account, description, amount in (
            ("101500", "TICKET SALES CLEARING", vt["net"]),
            ("410100", "SERVICE FEES", -vt["fee"]),
            ("215000", "TICKET TAX PAYABLE", -vt["tax"]),
            ("218000", "HOLDBACK RESERVE", -hold),
            ("218000", "HOLDBACK RELEASED", release),
            ("111600", "ACH RETURN SUSPENSE", principal),
            ("410200", "BANK RETURN FEES", -bank_fee),
            ("115400", "MERCHANT ADVANCES", advance),
            ("205000", "VENUE PAYABLE", bounded(cash - payable, 11)),
            ("205000", "VENUE PAYOUT", paid),
            ("101000", "OPERATING CASH", -paid),
            ("205000", "BALANCE WRITTEN OFF", written),
            ("690000", "BAD DEBT EXPENSE", -written),
        ):
            if amount:
                encoded = digits(amount, 11)
                if amount < 0:
                    encoded = encoded[:-1] + "pqrstuvwxy"[int(encoded[-1])]
                self.ledger.append(f"D{self.date}{account}{key}{encoded}{description}")
                t["debits" if amount > 0 else "credits"] += abs(amount)
        return paid

    @property
    def credit(self):
        return sum(amount for _, amount in self.ach.values())

    def summary(self):
        self.section = "SETTLEMENT SUMMARY"
        self.new_page()
        t = self.totals
        summary = [
            ("TRANSACTIONS READ", edit_count(t["read"]), ""),
            ("TRANSACTIONS SETTLED", edit_count(t["settled"]), ""),
            ("TRANSACTIONS REJECTED", edit_count(t["rejected"]), ""),
        ]
        if t["withdrawn"]:
            summary.append(("TRANSACTIONS WITHDRAWN", edit_count(t["withdrawn"]), ""))
        summary.extend([
            ("KIOSK TRANSACTIONS", edit_count(t["kiosk"]), ""),
            ("VENUES SETTLED", edit_count(t["venues"]), ""),
        ])
        for label, field, sign in (
            ("NET SALES", "net", "-"), ("SERVICE FEES", "fee", "-"),
            ("TICKET TAX", "tax", "-"), ("HOLDBACK RESERVED", "hold", ""),
            ("HOLDBACK RELEASED", "release", ""),
        ):
            summary.append((label, picture(t[field], "ZZ,ZZZ,ZZ9.99" + sign), ""))
        summary.extend([
            ("ACH CREDITS", edit_count(len(self.ach)), picture(sum(self.paid[key] for key in self.ach), "$$$,$$$,$$9.99")),
            ("CHECKS ISSUED", edit_count(t["check_count"]), picture(t["check_total"], "$$$,$$$,$$9.99")),
            ("BALANCES CARRIED FORWARD", picture(t["carried"], "ZZ,ZZZ,ZZ9.99-"), ""),
            ("BALANCES WRITTEN OFF", picture(t["written"], "ZZ,ZZZ,ZZ9.99"), ""),
            ("ERRORS", edit_count(t["errors"] % 100000), ""),
            ("WARNINGS", edit_count(t["warnings"] % 100000), ""),
            ("ACH EFFECTIVE DATE", mdy(self.night.effective), ""),
        ])
        if self.night.month_end:
            summary.append(("MONTH-END HOLDBACK RELEASE", "APPLIED", ""))
        for index, (label, value, other) in enumerate(summary):
            self.print_line(f"    {fixed(label, 30)}{fixed(value, 16)}  {other}", 1 + (index == 0))

    def write(self, output):
        n, t = self.night, self.totals
        day = self.date[2:]
        batch = "99900000" + n.run.zfill(7)
        ach = [
            f"101 9990000011846002317{day}{n.cutoff}{n.mod}094101"
            f"{fixed('CITY CLEARING BANK', 23)}HOUSE LIGHTS BOX OFFICE        ",
            f"5220{fixed('HOUSE LIGHTS', 36)}1846002317CCDSETTLEMENT"
            f"{day[2:]}{day[:2]}{n.effective[2:]}   1{batch}",
            *self.entries,
        ]
        entries = len(self.entries)
        blocks = (entries + 13) // 10
        entry_hash = digits(sum(int(routing[:8]) for routing, _ in self.ach.values()), 10)
        amounts = entry_hash + "0" * 12 + digits(self.credit, 12)
        ach.append(f"8220{entries:06}{amounts}1846002317{' ' * 25}{batch}")
        ach.append(f"9000001{blocks:06}{entries:08}{amounts}{' ' * 39}")
        ach.extend(["9" * 94] * (blocks * 10 - len(ach)))
        self.ledger.append(f"T{self.date}{len(self.ledger):06}"
                           f"{digits(t['debits'], 13)}{digits(t['credits'], 13)}")
        self.exceptions.append(f"EXCEPTIONS {count(t['errors'] + t['warnings'])}"
                               f"  ERRORS {count(t['errors'])}  WARNINGS {count(t['warnings'])}")
        carry = [key + ("-" if key in self.negative_carry else "+") + digits(cash, 9) + digits(hold, 9) + day
                 for key, (cash, hold, day) in sorted(self.carry.items())]
        for name, data in (
            ("PAYOUT.ACH", "".join(ach)), ("STMT.RPT", "".join(self.statement)),
            ("GLINTF.DAT", "".join(row + "\n" for row in self.ledger)),
            ("EXCEPT.RPT", "".join(row + "\n" for row in self.exceptions)),
            ("CARRY.NEW", "".join(row + "\n" for row in carry)),
        ):
            (output / name).write_bytes(data.encode("ascii"))

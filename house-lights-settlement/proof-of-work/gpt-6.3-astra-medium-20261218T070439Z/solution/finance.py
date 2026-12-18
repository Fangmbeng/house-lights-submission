"""Fixed-width nightly accounting. Amounts are integer cents."""
from collections import defaultdict, Counter
from itertools import groupby
from datetime import date, timedelta
from functools import lru_cache

HOLIDAYS = set('20261126 20261225 20270101 20270118 20270215 20270531 20270705 20270906 20271011 20271111 20271125 20271224'.split())
REGIONS = dict(zip('NE MA SE MW SW PC'.split(), 'NORTHEAST MID-ATLANTIC SOUTHEAST MIDWEST SOUTHWEST PACIFIC'.split()))
REASONS = ['', 'CHARGEBACK OVER 500.00 - REVIEW', 'NEGATIVE BALANCE CARRIED',
         'VENUE CLOSED - BALANCE WRITTEN OFF', 'BELOW MINIMUM PAYOUT - CARRIED',
         'NO TAX RATE FOR SHOW DATE', 'CARRIED BALANCE - UNKNOWN VENUE',
         'ROUTING NO. INVALID - CHECK SENT', 'FEE PLAN NOT ON FILE - NO FEES']
REASONS += ['ACH RETURN - ' + s for s in ('UNKNOWN VENUE', 'STALE SEQUENCE', 'ZERO PRINCIPAL', 'NO OPEN ITEM', 'ITEM CONFLICT', 'REVERSAL LIMITED', 'FEE ADJUSTMENT')]
REASONS += ['FOREIGN TENDER - RATE ADJUSTMENT']
REASONS += ['REVISION - ' + s for s in ('NO VALID TICKET', 'AFTER CUTOFF', 'INELIGIBLE TYPE', 'STALE VERSION', 'WRONG OWNER', 'INVALID ACTION', 'UNKNOWN VENUE', 'VENUE CLOSED', 'INVALID TOTALS')]
REASONS += ['ADVANCE - ' + s for s in ('UNKNOWN VENUE', 'STALE ADVICE', 'VENUE CONFLICT', 'STUB MISMATCH')]
ERRORS = ['', 'NON-NUMERIC FIELD', 'UNKNOWN VENUE', 'INVALID TRANSACTION TYPE', 'DUPLICATE TRANSACTION ID', 'AMOUNT SIGN INVALID FOR TYPE', 'INVALID SHOW DATE OR TIME', 'SALE FOR A PAST SHOW', 'SALE AT A CLOSED VENUE']


def wrap(x, mod=10**11):
    return x%mod if x >= 0 else -((-x)%mod)


def trunc(x, y):
    return x//y if x >= 0 else -((-x)//y)


def rounded(x, y=100000):
    return (x + y//2)//y if x >= 0 else -((-x + y//2)//y)


def packed(b):
    return int(b.hex()[:-1])*(-1 if b[-1] & 15 == 13 else 1)


def records(path, n):
    data = path.read_bytes()
    return [data[i:i + n] for i in range(0, len(data), n)]


@lru_cache(8192)
def valid(day):
    try:
        return date.fromisoformat(day).year >= 1601
    except ValueError:
        return False


def money(x, n=6, sign='', blank=False, fill=' '):
    v = abs(x)%10**(n + 2)
    w = n + (n - 1)//3 + 3
    if blank and not v:
        return ' '*(w + len(sign))
    return f'{v//100:,}.{v%100:02}'.rjust(w, fill) + (sign if x < 0 and v else ' '*len(sign))


def dollar(x, n):
    value = abs(x)//100
    digits = str(value%10**(n + 1))[-n:]
    chunks = []
    while digits:
        chunks.append(digits[-3:])
        digits = digits[:-3]
    return ('$' + ','.join(reversed(chunks)) + f'.{abs(x)%100:02}').rjust(n + (n - 1)//3 + 4)


def stub(r):
    v, b, s, t = r[:5], r[5], r[6:8], r[8:11]
    p, q = int(r[12:22]), int(r[22:34])
    ticket = f'{b}/{s}/{t}'
    slot, rev = f'{int(s):2}', f'{int(t):3}'
    form = r[11]
    if form == 'A':
        key = v + '/' + ticket
        a = dollar(p, 5) + ('CR' if p < 0 and p%10**8 else "  ")
        z = dollar(q, 8)
    elif form == 'B':
        key = f'{v}-{b}{slot}-{rev}'
        a = money(p, 6, 'DB', fill='*')
        z = money(q, 6, '-', True)
    elif form == 'C':
        key = ticket + ' ' + v
        a = ('-' if p < 0 else '+') + (money(p) if abs(p) < 10**8 else f"{abs(p)//100%10**6:07,}.{abs(p)%100:02}")
        z = money(q, 9)[:-1] + ('-' if q < 0 else ' ')
    else:
        key = f'{b}:{slot}:{rev} {v}'
        a = money(p, 6, '-', True)
        z = f'{abs(q)//100:,}'.rjust(11, '*') + ('DB' if q <= -100 else '  ')
    return f'{key:14}{a:14}{z:14}'


class Night:
    def __init__(self, path):
        def lines(name):
            return (path/(name + '.DAT')).read_text().splitlines()
        self.control = c = lines('CONTROL')[0]
        self.day = c[:8]
        d = date.fromisoformat(self.day)
        nxt = d + timedelta(days=1)
        self.end = nxt.month != d.month
        while nxt.weekday() >= 5 or nxt.strftime('%Y%m%d') in HOLIDAYS:
            nxt += timedelta(days=1)
        self.eff = nxt.strftime('%Y%m%d')
        self.venues = {r[:5]: r.ljust(84) for r in lines('VENUES')}
        self.plans = {}
        for r in lines('FEEPLAN'):
            tiers = [(int(r[i:i + 9]), int(r[i + 9:i + 13])) for i in range(8, 8 + 13*int(r[7]), 13)]
            self.plans[r[:4]] = int(r[4:7]), tiers, int(r[47:54]), int(r[54:59]), int(r[59:63]), int(r[63:67])
        self.tax = defaultdict(dict)
        for r in lines('TAXRATE'):
            self.tax[r[:4]].setdefault(('20' if r[4:6] < '50' else '19') + r[4:10], int(r[10:15]))
        self.carry = tuple((r[:5], int(r[5:15]), int(r[15:24]), r[24:32]) for r in lines('CARRY'))
        self.trans = [r[i:i + 50].ljust(50) for r in lines('TRANS') for i in range(0, max(1, len(r)), 50)]
        self.adjust = sorted(records(path/'ADJUST.DAT', 36), key=lambda r:r[:10])
        self.returns = records(path/'RETURNS.DAT', 28)
        self.advice = lines('ADVICE')

    def fees(self, r, sold, net, refund, cb):
        plan = self.plans.get(r[38:42])
        if not plan:
            return 0
        each, tiers, cap, floor, pct, charge = plan
        fee = wrap(sold*each)
        if net > 0:
            rate = next((p for limit, p in tiers if net < limit), tiers[-1][1])
            fee = wrap(fee + net*rate//10000)
        if cap:
            fee = min(cap, fee)
        if sold:
            fee = max(fee, floor)
        return wrap(fee - trunc(refund*pct, 10000) + cb*charge)

    def rate(self, r, day):
        rates = self.tax[r[42:46]]
        return rates.get(max((d for d in rates if d <= day), default=''))


class Settlement:
    def bank(self, owner):
        items = {}
        residue = Counter()
        self.bankdata = defaultdict(lambda:[0, 0, 0, 0, 0])
        for row in self.night.returns:
            v = row[:5].decode()
            if v == '?????':
                v = owner
            k = row[5:8]
            trace = row[8:18].decode()
            seq, x, rate = packed(row[18:20]), packed(row[20:25]), packed(row[25:])
            last, bal, who, ref, locked = items.get(k, (0, 0, v, trace, rate))
            if v not in self.night.venues:
                code = 9
            elif seq <= last:
                code = 10
            elif not x:
                code = 11
            elif not bal and x < 0:
                code = 12
            elif bal and (v != who or trace != ref):
                code = 13
            else:
                if not bal:
                    locked = rate
                if x < -bal:
                    x = -bal
                    self.warn(14, v, x, trace)
                carry = residue[k[0]]
                exact = x*locked + carry
                fee = rounded(exact)
                if x > 0 and locked != rate:
                    self.warn(15, v, fee - rounded(x*rate + carry), trace)
                residue[k[0]] = exact - fee*100000
                items[k] = seq, (bal + x)%10**12, v, trace, locked
                data = self.bankdata[v]
                data[0] = 1
                data[1] = wrap(data[1] + x)
                data[2] = wrap(data[2] + fee)
                continue
            self.warn(code, v, x, trace)
        items = {}
        for r in self.night.advice:
            v, k, num, x = r[:5], r[5:8], int(r[8:11]), int(r[12:22])
            prev, who, y = items.get(k, (0, v, 0))
            if v not in self.night.venues:
                code = 26
            elif num <= prev:
                code = 27
            elif who != v:
                code = 28
            elif r[34:] != stub(r):
                code = 29
            else:
                items[k] = num, v, x
                data = self.bankdata[v]
                data[3] += 1
                data[4] = wrap(data[4] + x - y)
                continue
            self.warn(code, v, x, r[5:11])

    def tickets(self, extra, refunds, scans, closed):
        night = self.night
        rows = night.trans + [line.ljust(50) for line in extra if line]
        sales = {}
        # Refund IDs are reserved and have no FX quote. Resolve their venue
        # after the final live sales are known.
        self.read = len(rows) + len(refunds)
        rows.sort(key=lambda r:r[:10])
        prev = ' '*10
        adj = iter(night.adjust)
        j = next(adj, None)
        fx = Counter()
        tickets = []
        for r in rows:
            key, v, show, t = r[:10], r[10:15], r[15:27], r[27]
            while j and j[:10].decode() < key:
                self.warn(17, j[10:15].decode(), packed(j[31:]), j[:10].decode())
                j = next(adj, None)
            if key == prev:
                code = 4
            elif not (show.isdigit() and r[28:31].isdigit() and r[31] in '+-' and r[32:41].isdigit()):
                code = 1
            elif v not in night.venues:
                code = 2
            elif t not in 'SRCKX':
                code = 3
            else:
                q, x = int(r[28:31]), int(r[31:41])
                if (t == 'S' and x < 0) or (t in 'RC' and x > 0) or (t == 'K' and x):
                    code = 5
                elif not valid(show[:8]) or show[8:] > '2359':
                    code = 6
                elif t == 'S' and show[:8] < night.day:
                    code = 7
                elif t == 'S' and night.venues[v][46] == 'C':
                    code = 8
                else:
                    code = 0
            prev = key
            if code:
                self.errors += 1
                self.exc.append(f'E{code:02} {key} {v} {ERRORS[code]:32} {r[31:41]}'.rstrip())
                continue
            void = False
            version = 0
            while j and j[:10].decode() == key:
                who, dest, action = j[10:15].decode(), j[15:20].decode(), chr(j[20])
                num, prior = packed(j[21:23]), packed(j[23:25])
                dq, dx = packed(j[29:31]), packed(j[31:])
                nq, nx = (q + dq, x + dx) if action == 'A' else (dq, dx)
                if j[25:29].decode() > night.control[12:16]:
                    code = 18
                elif t not in 'SR':
                    code = 19
                elif prior != version or num <= version:
                    code = 20
                elif who != v:
                    code = 21
                elif void != (action == 'R') or (action == 'W' and (dest != who or dq or dx)):
                    code = 22
                elif action == 'W':
                    void, version = True, num
                elif dest not in night.venues:
                    code = 23
                elif t == 'S' and night.venues[dest][46] == 'C':
                    code = 24
                elif not 1 <= nq <= 999 or abs(nx) > 999999999 or (nx < 0 if t == 'S' else nx > 0):
                    code = 25
                else:
                    void, version, v, q, x = False, num, dest, nq, nx
                if code:
                    self.warn(code, who, dx, key)
                    code = 0
                j = next(adj, None)
            if void:
                self.withdrawn += 1
                continue
            if closed and t == 'S' and key.startswith('T'):
                sales[key[1:]] = v
            if x and r[43:].strip():
                desk, rate = int(r[43:45]), int(r[45:])
                local = wrap(x*rate if desk < 50 else trunc(x*10**8, rate), 10**15)
                tender = rounded(local, 10000)
                local = wrap(local + fx[desk], 10**15)
                booked = rounded(local, 10000)
                fx[desk] = local - booked*10000
                x = wrap(booked, 10**9)
                if booked != tender:
                    self.warn(16, v, x, key)
            tickets.append((night.venues[v][35:38], v, show, key, t, q, x, r[41:43]))
        while j:
            self.warn(17, j[10:15].decode(), packed(j[31:]), j[:10].decode())
            j = next(adj, None)
        for p, v, x in refunds:
            v = sales.get(p, v)
            m = scans[p][0]
            tickets.append((night.venues[v][35:38], v, night.day + f'{m//60:02}{m%60:02}', 'G' + p, 'R', 1, -x, 'GP'))
        tickets.sort()
        return tickets

    def __init__(self, night, extra, opening, owner, gates, scans, closed=False, output=None):
        self.night = night
        self.printing = output is not None
        self.day = night.day
        self.exc = ['SETTLEMENT EXCEPTIONS  BUSINESS DATE ' + self.day]
        self.warnings = self.errors = self.withdrawn = self.page = self.kiosk = 0
        self.ach = {}
        self.pay = {}
        self.carry = {}
        self.gl = []
        self.statement = []
        self.total = Counter()
        self.opening = {}
        for v, x, h, d in opening:
            if v not in night.venues:
                self.warn(6, v, x)
            else:
                self.opening[v] = x, h, d
        self.bank(owner)
        tickets = self.tickets(extra, gates['refunds'], scans, closed)
        idle = self.opening.keys() | self.bankdata.keys()
        for reg, group in groupby(tickets, lambda t:t[0]):
            self.newpage('REGION ' + reg + REGIONS.get(reg.rstrip(), 'UNKNOWN'))
            self.region = Counter()
            for v, rows in groupby(group, lambda t:t[1]):
                idle.discard(v)
                self.venue(v, rows)
            a = self.region
            self.room(2)
            self.line(f"  REGION {reg} TOTALS VENUES {a['venues']%1000:3}  NET SALES {money(a['net'],7,'-')}  FEES {money(a['fee'],6,'-')}  TAX {money(a['tax'],6,'-')}  PAID {dollar(a['paid'],7)}", 2)
        if idle:
            self.newpage('VENUES WITHOUT ACTIVITY')
            for v in sorted(idle):
                self.venue(v, None)
        self.credit = sum(self.ach.values())
        if output:
            self.finish(output, len(tickets))

    def warn(self, code, v, x=None, key=''):
        self.warnings += 1
        if self.printing:
            amount = '' if x is None else money(x, 6, '-')
            self.exc.append(f'W{code:02} {key:10} {v} {REASONS[code]:32.32} {amount}'.rstrip())

    def newpage(self, section=None):
        if section:
            self.section = section
        self.page += 1
        self.lines = 5
        if self.printing:
            d = self.day
            self.statement.append(f'\fHOUSE LIGHTS BOX OFFICE{" "*31}NIGHTLY VENUE SETTLEMENT{" "*42}PAGE {self.page%10000:4}\n'
                f'BUSINESS DATE {d[4:6]}/{d[6:]}/{d[:4]}      RUN {self.night.control[8:12]}      {self.section.rstrip()}\n\n'
                '  SHOW DATE TIME   SOLD COMP  REF       GROSS    REFUNDS  CHARGEBKS    NET SALES       TAX  ISSUED\n  ' + '-'*96)

    def room(self, n):
        if self.lines + n > 56:
            self.newpage()

    def line(self, s, n=1):
        if self.printing:
            self.statement.append('\n'*n + s.rstrip())
        self.lines += n

    def shows(self, v, r, rows):
        gross = refund = charge = exchange = sold = cb = tax = 0
        for show, group in groupby(rows, lambda t:t[2]):
            s = k = f = g = b = c = e = i = h = j = 0
            for _, _, _, key, t, q, x, ch in group:
                if t == 'S':
                    s += q
                    g += x
                elif t == 'K':
                    k += q
                elif t == 'R':
                    f += q
                    b += x
                    continue
                elif t == 'C':
                    c += x
                    h += 1
                    if x < -50000:
                        self.warn(1, v, x, key)
                    continue
                else:
                    e = wrap(e + x)
                    if ch != 'KS':
                        continue
                if ch == 'KS':
                    if not x:
                        continue
                    j += 1
                i += q
            self.kiosk += j%100000
            g, b, c = wrap(g), wrap(b), wrap(c)
            net = wrap(g + b + c + e)
            rate = self.night.rate(r, show[:8])
            if rate is None and net:
                self.warn(5, v, net, show[:8])
            tx = wrap(rounded(net*(rate or 0)), 10**9)
            if self.printing:
                self.room(1)
                self.line(f"  {show[4:6]}/{show[6:8]}/{show[2:4]} {show[8:10]}:{show[10:]}  {s%10000:4} {k%10000:4} {f%10000:4}  {money(g)}  {money(b,5,blank=True)}  {money(c,5,blank=True)}  {money(net,6,'-')}  {money(tx,4,'-')}  {i%100000:5}")
            sold += s%100000
            cb += h%1000
            gross += g
            refund += b
            charge += c
            exchange = wrap(exchange + e)
            tax = wrap(tax + tx)
        return wrap(gross), wrap(refund), wrap(charge), exchange, sold%10**7, cb%10**5, tax

    def venue(self, v, rows):
        night = self.night
        r = night.venues[v]
        status = r[46]
        inc, res, old = self.opening.get(v, (0, 0, self.day))
        ret, principal, bankfee, count, advance = self.bankdata[v]
        extra = ret + bool(count)
        self.room(3 if rows else 4 + extra)
        label = {'A': 'ACTIVE', 'S': 'SUSPENDED', 'C': 'CLOSED'}.get(status, status)
        self.line(f'VENUE {v}  {r[5:35]}  PLAN {r[38:42]}  JURIS {r[42:46]}  STATUS {label}', 2)
        net = fee = tax = hold = 0
        if rows:
            gross, refund, charge, exchange, sold, cb, tax = self.shows(v, r, rows)
            net = wrap(gross + refund + charge + exchange)
            if r[38:42] not in night.plans:
                self.warn(8, v)
            fee = night.fees(r, sold, net, refund, cb)
            # Production applies holdback even for suspended activity.
            # The reserve field is unsigned and discards the sign.
            if net > 0:
                hold = abs(wrap(trunc((net - fee - tax)*int(r[47:50]), 1000)))
        res = abs(wrap(res + hold))
        release = 0
        if status == 'C' or (night.end and status == 'A'):
            release, res = res, 0
        due = wrap(net - fee - tax - hold + inc + release + principal - bankfee + advance)
        paid = out = loss = 0
        desc = ''
        if status == 'S':
            desc = 'PAYMENT SUSPENDED - CARRIED FORWARD'
        if due > 0 and status != 'S' and (status == 'C' or due >= int(r[50:56])):
            paid = self.pay[v] = due
            route = r[57:66]
            check = r[56] == 'K' or route == '000000000'
            if not check and sum(int(d)*w for d, w in zip(route, [3, 7, 1]*3))%10:
                self.warn(7, v, due)
                check = True
            if check:
                num = (int(night.control[17:23]) + len(self.pay) - len(self.ach) - 1)%10**6
                desc = f'PAID BY CHECK NO. {num:06}  AMOUNT ' + money(due, fill='*')
            else:
                self.ach[v] = due%10**10
                desc = 'PAID BY ACH  TRACE ' + self.trace(len(self.ach) - 1)
        if status == 'C' and due < 0:
            loss = due
            self.warn(3, v, due)
            desc = 'FINAL SETTLEMENT - WRITTEN OFF ' + money(due)
        # The final-settlement paragraph falls through to carry-forward.
        if not paid or status == 'C':
            out = due
            if due < 0:
                self.warn(2, v, due)
                desc = desc or 'OWED BY VENUE - CARRIED FORWARD ' + money(due)
            elif due and status == 'A':
                self.warn(4, v, due)
                desc = desc or 'BELOW MINIMUM - CARRIED FORWARD ' + money(due)
        if status != 'C' and (out or res):
            self.carry[v] = (out, res, self.day if rows else old)
        if not self.printing:
            return
        if rows:
            self.room(5 + extra)
            self.line(f'    GROSS SALES   {money(gross)}    REFUNDS   {money(refund)}    CHARGEBACKS {money(charge,5)} ({cb%100:2})', 2)
            self.line(f"    NET SALES     {money(net,6,'-')}   FEES      {money(fee,5,'-')}    TICKET TAX  {money(tax,5,'-')}")
            self.line(f"    HOLDBACK      {money(hold,5)}     RELEASED  {money(release,blank=True)}    CARRIED IN  {money(inc,6,'CR')}")
            self.region.update(venues=1, net=net, fee=fee, tax=tax, paid=paid)
            self.total.update(venues=1, net=net, fee=fee, tax=tax, hold=hold)
        if ret:
            self.line(f"    ACH RETURNS   {money(principal,6,'CR')}  BANK FEE   {money(bankfee,6,'-')}   ADJUSTMENT   {money(wrap(principal-bankfee),6,'CR')}")
        if count:
            self.line(f"    MERCHANT ADVANCES   {money(advance,8,'-')}    ACCEPTED   {count:5}")
        payable = dollar(due, 6) + ('CR' if due < 0 and due%10**9 else '  ')
        if rows:
            self.line(f'    PAYABLE       {payable}   {desc}')
        else:
            self.line(f"    CARRIED IN  {money(inc,6,'CR')}    RELEASED  {money(release,blank=True)}    PAYABLE  {payable}")
            self.line('    ' + desc)
        self.total.update(release=release, out=out, loss=loss, paid=paid, ach=paid if v in self.ach else 0)
        entries = [
            (101500, net, 'TICKET SALES CLEARING'), (410100, -fee, 'SERVICE FEES'),
            (215000, -tax, 'TICKET TAX PAYABLE'), (218000, -hold, 'HOLDBACK RESERVE'),
            (218000, release, 'HOLDBACK RELEASED'), (111600, principal, 'ACH RETURN SUSPENSE'),
            (410200, -bankfee, 'BANK RETURN FEES'), (115400, advance, 'MERCHANT ADVANCES'),
            (205000, wrap(inc - due), 'VENUE PAYABLE'), (205000, paid, 'VENUE PAYOUT'),
            (101000, -paid, 'OPERATING CASH'), (205000, loss, 'BALANCE WRITTEN OFF'),
            (690000, -loss, 'BAD DEBT EXPENSE')]
        for acct, x, text in entries:
            if x:
                val = f'{abs(x):011}'
                if x < 0:
                    val = val[:-1] + chr(112 + abs(x)%10)
                self.gl.append(f'D{self.day}{acct}{v}{val}{text}')
                self.total['debit' if x > 0 else 'credit'] += abs(x)

    def trace(self, i):
        return f'99900000{(int(self.night.control[23:30])+i)%10**7:07}'

    def payout(self):
        c = self.night.control
        batch = '99900000' + '000' + c[8:12]
        records = ['101 9990000011846002317' + c[2:8] + c[12:17] + '094101CITY CLEARING BANK     HOUSE LIGHTS BOX OFFICE        ',
                 '5220HOUSE LIGHTS' + ' '*24 + '1846002317CCDSETTLEMENT' + c[4:8] + c[2:4] + self.night.eff[2:] + '   1' + batch]
        hashval = 0
        for i, (v, x) in enumerate(self.ach.items()):
            r = self.night.venues[v]
            hashval += int(r[57:65])
            records.append(('632' if r[83] == 'S' else '622') + r[57:83] + f'{x:010}HL{v}{c[2:8]}  ' + r[5:27].upper() + '  0' + self.trace(i))
        n = len(self.ach)
        blocks = (n + 13)//10
        totals = f'{hashval%10**10:010}000000000000{self.credit%10**12:012}'
        records.extend([f'8220{n:06}' + totals + '1846002317' + ' '*25 + batch,
                        f'9000001{blocks:06}{n:08}' + totals + ' '*39])
        return ''.join(records) + '9'*(94*(blocks*10 - n - 4))

    def finish(self, path, settled):
        self.newpage('SETTLEMENT SUMMARY')
        a = self.total
        def summary(label, value, second=''):
            if isinstance(value, int):
                value = f'{value%1000000:7,}'
            self.line(f'    {label:30}{value:18}{second}', 2 if self.lines == 5 else 1)
        summary('TRANSACTIONS READ', self.read)
        summary('TRANSACTIONS SETTLED', settled)
        summary('TRANSACTIONS REJECTED', self.errors)
        if self.withdrawn:
            summary('TRANSACTIONS WITHDRAWN', self.withdrawn)
        summary('KIOSK TRANSACTIONS', self.kiosk)
        summary('VENUES SETTLED', a['venues'])
        for label, key, sign in [('NET SALES', 'net', '-'), ('SERVICE FEES', 'fee', '-'), ('TICKET TAX', 'tax', '-'), ('HOLDBACK RESERVED', 'hold', ''), ('HOLDBACK RELEASED', 'release', '')]:
            summary(label, money(a[key], 8, sign))
        summary('ACH CREDITS', len(self.ach), dollar(a['ach'], 8))
        summary('CHECKS ISSUED', len(self.pay) - len(self.ach), dollar(a['paid'] - a['ach'], 8))
        summary('BALANCES CARRIED FORWARD', money(a['out'], 8, '-'))
        summary('BALANCES WRITTEN OFF', money(a['loss'], 8))
        summary('ERRORS', self.errors%100000)
        summary('WARNINGS', self.warnings%100000)
        d = self.night.eff
        summary('ACH EFFECTIVE DATE', d[4:6] + '/' + d[6:] + '/' + d[:4])
        if self.night.end:
            summary('MONTH-END HOLDBACK RELEASE', 'APPLIED')
        self.exc.append(f'EXCEPTIONS {(self.errors+self.warnings)%10000:4}  ERRORS {self.errors%10000:4}  WARNINGS {self.warnings%10000:4}')
        self.gl.append(f"T{self.day}{len(self.gl):06}{a['debit']%10**13:013}{a['credit']%10**13:013}")
        (path/'GLINTF.DAT').write_text('\n'.join(self.gl) + '\n')
        (path/'STMT.RPT').write_text(''.join(self.statement) + '\n')
        (path/'EXCEPT.RPT').write_text('\n'.join(self.exc) + '\n')
        (path/'PAYOUT.ACH').write_text(self.payout())
        (path/'CARRY.NEW').write_text(''.join(f"{v}{'-' if x<0 else '+'}{abs(x)%10**9:09}{h%10**9:09}{d}\n" for v, (x, h, d) in sorted(self.carry.items())))

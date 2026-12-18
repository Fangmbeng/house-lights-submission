"""Bank comparison for a single show with many possible gross totals."""
from collections import Counter, defaultdict
from math import lcm, prod
from finance import rounded, wrap


def schedules(j):
    layers = j.graph()
    def visit(i, balance, rows):
        if i == len(layers):
            yield rows
            return
        for end, options in layers[i][balance].values():
            yield from visit(i + 1, end, rows + (tuple(sorted(options)),))
    return list(visit(0, 0, ()))


def payment_table(day, opening, v, show):
    # All other venues are idle. Their payments are constant over the
    # alternative gross amounts, even when the active venue is unpaid.
    n = day.night
    other = day.run((), tuple(row for row in opening if row[0] != v)).ach
    cash, res = next(((x, y) for k, x, y, d in opening if k == v), (0, 0))
    r = n.venues[v]
    if r[56] == 'K':
        return other, lambda x:0
    rate = n.rate(r, show) or 0
    pct = int(r[47:50])
    minimum = max(1, int(r[50:56]))
    qty = 2*len(day.j.shifts)
    def compute(gross):
        tax = wrap(rounded(gross*rate), 10**9)
        net = gross - tax - n.fees(r, qty, gross, 0, 0)
        hold = abs(net*pct)//1000
        due = cash + net - hold + (res + hold if n.end else 0)
        return due if due >= minimum else 0
    return other, compute


# With at most 4**24 histories, a coefficient fits in 7 bytes. Multiplying
# by a shift polynomial is a sum of shifts, with no carry between cents.
def distribution(factors):
    value = 1
    for row in factors:
        value = sum(value << (56*d) for d in row)
    return value


def coefficients(value, limit):
    data = value.to_bytes(7*(limit + 1), 'little')
    return [int.from_bytes(data[i:i + 7], 'little') for i in range(0, len(data), 7)]


def marginals(factors, targets):
    # For each leaf form the product of all *other* factors. An entire
    # subtree can share the work of incorporating the opposite subtree.
    limit = sum(map(max, factors))
    if targets is None:
        total = prod(map(len, factors))
        return [[total//len(row)]*len(row) for row in factors]
    # For dense bank ranges mask all qualifying coefficients at once.
    # Reduction modulo radix - 1 adds their digits without overflow.
    if len(targets) > 500:
        bits = bytearray(7*(limit + 1))
        for t in targets:
            bits[t*7:t*7 + 7] = b'\xff'*7
        selected = int.from_bytes(bits, 'little')
    result = []
    def visit(start, end, value):
        if start + 1 == end:
            row = factors[start]
            size = limit - max(row) + 1
            if len(targets) > 500:
                result.append([(value & (selected >> (56*d))) % (2**56 - 1) for d in row])
                return
            data = value.to_bytes(size*7, 'little')
            def count(d):
                return sum(int.from_bytes(data[7*(t - d):7*(t - d + 1)], 'little') for t in targets if d <= t < d + size)
            result.append([count(d) for d in row])
        else:
            middle = (start + end)//2
            for a, b, c, d in ((start, middle, middle, end), (middle, end, start, middle)):
                other = value
                for row in factors[c:d]:
                    other = sum(other << (56*x) for x in row)
                visit(a, b, other)
    visit(0, len(factors), 1)
    return result


def winner(j, rows, factors, targets):
    # Encode lexicographic order in two low bits per shift below the
    # additive breaks. Prune totals that cannot reach any eligible target.
    preferred = tuple(min((s for s in opts if s in scores), key=lambda s:scores[s][1:])
                    for opts, scores in zip(rows, j.scores))
    if targets is None or sum(row[opts.index(s)] for s, row, opts in zip(preferred, factors, rows)) in targets:
        return preferred
    width = len(rows)*2
    reachable = [0]
    mask = 0
    for x in targets:
        mask |= 1 << x
    reachable[0] = mask
    for row in reversed(factors):
        prior = 0
        for d in row:
            prior |= reachable[-1] >> d
        reachable.append(prior)
    states = {0: 0}
    for i, (opts, row) in enumerate(zip(rows, factors)):
        choices = {}
        for k, (seq, d) in enumerate(zip(opts, row)):
            if seq not in j.scores[i]:
                continue
            cost = (j.scores[i][seq][1] << width) + (k << (width - 2*i - 2))
            if d not in choices or choices[d] > cost:
                choices[d] = cost
        mask = reachable[-2 - i]
        bits = mask.to_bytes((mask.bit_length() + 7)//8 + 1, 'little')
        new = {}
        for d, cost in choices.items():
            for x, prev in states.items():
                y = x + d
                if y//8 < len(bits) and bits[y//8] & (1 << (y%8)):
                    val = prev + cost
                    if y not in new or val < new[y]:
                        new[y] = val
        states = new
    code = min(states.values())
    return tuple(row[(code >> (width - 2*i - 2)) & 3] for i, row in enumerate(rows))


def bulk(spec, days, valid, windows, rank):
    closed, today = days
    j = today.j
    choices = schedules(j)
    records = j.data['records']
    sample = records[choices[0][0][0][0]][0]
    venue = sample[10:15]
    amounts = [{s: sum(int(records[x][3*i + k][31:41]) for k, x in enumerate(s)) for s in row}
             for i, row in enumerate(j.shifts)]
    lower = sum(min(row.values()) for row in amounts)
    upper = sum(max(row.values()) for row in amounts)
    plans = []
    reachable = 0
    for rows in choices:
        base = 0
        factors = []
        mask = 1
        for row, prices in zip(rows, amounts):
            low = min(map(prices.get, row))
            base += low
            factor = tuple(prices[s] - low for s in row)
            factors.append(factor)
            new = 0
            for d in factor:
                new |= mask << d
            mask = new
        reachable |= mask << (base - lower)
        plans.append((rows, base, tuple(factors)))
    possible = reachable.to_bytes((upper - lower)//8 + 1, 'little')
    # Window matching is required only for the closest aggregate totals.
    gap = None
    tied = defaultdict(list)
    payments = {}
    for index, (p, opening, posts, ach) in enumerate(valid):
        other, amount = payment_table(today, opening, venue, sample[15:23])
        fixed = sum(other.values())
        payments[index] = other
        for gross in range(lower, upper + 1):
            x = gross - lower
            if not possible[x//8] & (1 << (x%8)):
                continue
            credit = amount(gross)
            error = abs(fixed + credit - spec['bank'])
            if gap is None or error < gap:
                gap = error
                tied.clear()
            if gap == error:
                tied[index, credit].append(gross)
    allowed = defaultdict(set)
    best = None
    for (index, credit), grosses in tied.items():
        ach = payments[index] | ({venue: credit} if credit else {})
        errors = windows(spec, days, [valid[index][-1], ach])
        if best is None or errors < best:
            best = errors
            allowed.clear()
        if errors == best:
            allowed[index].update(grosses)

    counts = Counter()
    entries = []
    for i, (rows, base, factors) in enumerate(plans):
        limit = sum(map(max, factors))
        values = coefficients(distribution(factors), limit)
        for index, grosses in allowed.items():
            p = valid[index][0]
            targets = tuple(sorted(x - base for x in grosses if base <= x <= base + limit and values[x - base]))
            if targets:
                key = (closed.j.schedule(p) if closed.j else (), i)
                n = sum(values[x] for x in targets)
                if n == prod(map(len, factors)):
                    targets = None
                counts[key] += n
                entries.append((key, index, i, targets, n))
    scale = lcm(*counts.values())
    combined = Counter()
    for key, index, i, targets, n in entries:
        weight = scale//counts[key]
        combined[i, targets] += weight
        if closed.j:
            closed.j.add(valid[index][0], weight*n)
    for (i, targets), weight in combined.items():
        rows, _, factors = plans[i]
        for row, opts, nums in zip(j.weights, rows, marginals(factors, targets)):
            for seq, n in zip(opts, nums):
                if n:
                    row[seq] += n*weight
    j.score()
    if closed.j:
        closed.j.score()
    # All orders in one schedule have identical risks.
    candidates = []
    for key, index, i, targets, n in entries:
        p = valid[index][0]
        path = tuple(next(s for s in opts if s in row) for row, opts in zip(j.scores, plans[i][0]))
        candidates.append((rank(days, (p, path))[0], index, i, targets))
    minimum = min(candidates)[0]
    winning = None
    paths = {}
    for risks, index, i, targets in candidates:
        if risks != minimum:
            continue
        if (i, targets) not in paths:
            rows, _, factors = plans[i]
            paths[i, targets] = winner(j, rows, factors, targets)
        q = paths[i, targets]
        p, opening, posts, _ = valid[index]
        score = rank(days, (p, q))
        if winning is None or score < winning:
            winning = score
            result = p, q, opening, posts, sum(counts.values()), best, []
    return result

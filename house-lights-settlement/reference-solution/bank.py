"""Reconcile the open-night journal against an external ACH control."""
from functools import lru_cache
from itertools import product
from math import lcm, prod

import recovery


def _schedules(menus, closing):
    """Each schedule fixes its shift boundaries. Its histories form a product
    of equal-damage local words before application of the ACH control."""
    _, edges = recovery._prefixes(menus)
    tail = recovery._suffixes(edges, closing)
    damage = tail[0][0][0]

    def walk(i, opening, prefix):
        if i == len(menus):
            yield prefix
            return
        best = tail[i][opening][0]
        for after, (loss, groups) in recovery._groups(menus[i], opening).items():
            rest = tail[i+1].get(after)
            if rest is not None and loss + rest[0] == best:
                for group in groups.values():
                    yield from walk(i+1, after, prefix + (tuple(group),))

    return damage, walk(0, 0, ())


def _ballots(data, menus, damage, populations):
    # A population contains the local indices of a schedule and each
    # index's number of surviving histories, prior to any vote scaling.
    counts = [sum(tallies[0]) for _, tallies in populations]
    scale = lcm(*counts)
    total = len(counts)*scale
    votes = [[0]*len(words) for words in menus]
    for (groups, tallies), count in zip(populations, counts):
        multiplier = scale // count
        for row, group, counts_by_word in zip(votes, groups, tallies):
            for index, number in zip(group, counts_by_word):
                row[index] += number*multiplier

    support, pairs, ranks = [], [], []
    for words, row in zip(menus, votes):
        matrix, edges, rank = recovery._rank(data, words, row, total)
        support.append(matrix)
        pairs.append(edges)
        ranks.append(rank)
    return dict(damage=damage, count=total, support=support, pairs=pairs), ranks, sum(counts)


def _result(record, ranks, paths, gap, histories):
    def rank(path):
        profile, breaks, sequence = [], 0, []
        for row, j in zip(ranks, path):
            risk, score, word = row[j]
            profile.extend(risk)
            breaks += score
            sequence.extend(word)
        profile.sort(reverse=True)
        return profile, breaks, sequence

    record['risks'], record['breaks'], record['choice'] = min(map(rank, paths))
    return record, gap, histories


def _general(data, target, price, menus, damage, schedules):
    seal = len(data['owners'])-1
    gap, pool = None, {}
    for groups in schedules:
        for path in product(*groups):
            sequence = tuple(s for row, j in zip(menus, path) for s in row[j].sequence+(seal,))
            difference = abs(price(sequence)-target)
            if gap is None or difference < gap:
                pool.clear()
                gap = difference
            if difference == gap:
                pool.setdefault(groups, []).append(path)
    populations = []
    for groups, paths in pool.items():
        columns = zip(*paths)
        populations.append((groups, [[col.count(j) for j in group]
                                     for group, col in zip(groups, columns)]))
    record, ranks, histories = _ballots(data, menus, damage, populations)
    paths = (p for winners in pool.values() for p in winners)
    return _result(record, ranks, paths, gap, histories)


def _reachable(factors):
    mask = 1
    for group in factors:
        old, mask = mask, 0
        for delta in set(group):
            mask |= old << delta
    return mask


def _nearest(mask, base, target, price):
    # A bit denotes an attainable gross. Collect every total at the best
    # distance, including both sides of the target and whole payout plateaus.
    gap, allowed = None, 0
    while mask:
        bit = mask & -mask
        gross = base + bit.bit_length()-1
        distance = abs(price(gross)-target)
        if gap is None or distance < gap:
            gap, allowed = distance, bit
        elif distance == gap:
            allowed |= bit
        mask ^= bit
    return gap, allowed


def _tallies(factors, allowed):
    """Marginal counts for one schedule, with gross normalized to its minimum."""
    # A radix larger than the total number of paths prevents all carries.
    # The digit sum of a masked polynomial is exact modulo radix minus one.
    octets = (prod(map(len, factors)).bit_length() + 8)//8
    width = 8*octets
    unit = (1 << width)-1
    bins = allowed.bit_count()
    if bins <= 512:
        wanted = [i for i, bit in enumerate(bin(allowed)[:1:-1]) if bit == '1']
    else:
        digits = bin(allowed)[2:].encode('ascii')
        keep = int.from_bytes(digits.replace(b'0', b'\x00'*octets).replace(b'1', b'\xff'*octets), 'big')

    def selected(values, choices):
        if bins == 1:
            return tuple((values >> (width*(wanted[0]-d))) & unit if d <= wanted[0] else 0
                         for d in choices)
        if bins <= 512:
            raw = values.to_bytes((values.bit_length()+7)//8, 'little')
            return tuple(sum(int.from_bytes(raw[(k-d)*octets:(k-d+1)*octets], 'little')
                             for k in wanted if k >= d) for d in choices)
        return tuple(((values << (width*d)) & keep) % unit for d in choices)

    def extend(values, start, end):
        for i in range(start, end):
            base = values
            for cost in factors[i][1:]:
                values += base << (width*cost)
        return values

    # Pass to each leaf the product for every other shift. The leaf's
    # individual monomials can then be applied independently.
    counts = [None]*len(factors)
    def visit(start, end, outside):
        if end == start+1:
            counts[start] = selected(outside, factors[start])
        else:
            mid = (start+end)//2
            visit(start, mid, extend(outside, mid, end))
            visit(mid, end, extend(outside, start, mid))

    visit(0, len(factors), 1)
    return tuple(counts)


def _combine(tied):
    # Merge tied products only when all but one coordinate are identical.
    # This preserves the exact union of histories before the bank filter.
    for i in range(len(tied[0])):
        if len(tied) == 1:
            break
        buckets = {}
        for groups in tied:
            key = groups[:i], groups[i+1:]
            buckets.setdefault(key, set()).update(groups[i])
        tied = [a + (tuple(sorted(options)),) + b for (a,b), options in buckets.items()]
    return tied


def _best_path(menus, groups, gross, allowed, ranks):
    # These products tie on risk. All shift words have the same length,
    # so a two-bit local order index per shift encodes the remaining lex tie.
    size = len(groups)
    orders = [sorted(range(len(row)), key=lambda j: row[j].sequence) for row in menus]
    items, baseline = [], 0
    for i, group in enumerate(groups):
        costs = {}
        base = min(gross[i])
        for j in group:
            if j not in ranks[i]:
                continue
            cents = gross[i][j] - base
            key = (ranks[i][j][1] << (2*size)) + (orders[i].index(j) << (2*(size-i-1)))
            if cents not in costs or key < costs[cents]:
                costs[cents] = key
        low = min(costs.values())
        baseline += low
        if len(costs) == 1:
            allowed >>= next(iter(costs))
        else:
            items.append(sorted((v-low, c) for c,v in costs.items()))

    # Suffix feasibility excludes prefixes that cannot meet the bank control.
    # Expensive alternatives come early so an incumbent prunes most branches.
    items.sort(key=lambda opts: opts[1][0], reverse=True)
    feasible = []
    for opts in reversed(items):
        feasible.append(bin(allowed)[:1:-1].encode('ascii'))
        old, allowed = allowed, 0
        for _, delta in opts:
            allowed |= old >> delta
    feasible.reverse()

    @lru_cache(None)
    def minimum(i, amount):
        if i == len(items):
            return 0
        row = feasible[i]
        best = None
        for penalty, delta in items[i]:
            if best is not None and penalty >= best:
                break
            following = amount+delta
            if following < len(row) and row[following] == 49:
                candidate = penalty+minimum(i+1, following)
                if best is None or candidate < best:
                    best = candidate
        return best

    score = baseline + minimum(0, 0)
    minimum.cache_clear()
    return tuple(order[(score >> (2*(size-i-1))) & 3] for i,order in enumerate(orders))


def _bulk(data, target, price, menus, damage, schedules):
    records = data['records']
    gross = [[sum(int(records[s][i*3+j][31:41]) for j,s in enumerate(word.sequence))
              for word in row] for i,row in enumerate(menus)]
    base = sum(map(min, gross))
    attainable, options = 0, []
    for groups in schedules:
        local = [[row[j] for j in group] for row, group in zip(gross, groups)]
        low = list(map(min, local))
        offset = sum(low)-base
        factors = tuple(tuple(v-start for v in row) for row,start in zip(local, low))
        reach = _reachable(factors)
        attainable |= reach << offset
        options.append((groups, factors, offset, reach))

    gap, allowed = _nearest(attainable, base, target, price)
    populations, cache = [], {}
    for groups, factors, offset, reach in options:
        valid = (allowed >> offset) & reach
        if not valid:
            continue
        if valid == reach:
            count = prod(map(len, groups))
            tallies = tuple((count//len(group),)*len(group) for group in groups)
        else:
            # Normalize within each factor so the first monomial is a unit.
            order = [sorted(range(len(row)), key=row.__getitem__) for row in factors]
            normal = tuple(tuple(row[j] for j in perm) for row,perm in zip(factors,order))
            key = normal,valid
            if key not in cache:
                cache[key] = _tallies(normal,valid)
            tallies = []
            for perm, counts in zip(order, cache[key]):
                row = [0]*len(perm)
                for j,n in zip(perm,counts):
                    row[j] = n
                tallies.append(row)
        populations.append((groups, tallies))

    record, ranks, histories = _ballots(data, menus, damage, populations)
    winning, tied = None, []
    for groups, tallies in populations:
        profile = []
        for row, group, counts in zip(ranks, groups, tallies):
            j = next(j for j,n in zip(group,counts) if n)
            profile.extend(row[j][0])
        profile.sort(reverse=True)
        if winning is None or profile < winning:
            winning, tied = profile, []
        if profile == winning:
            tied.append(groups)
    paths = (_best_path(menus, groups, gross, allowed, ranks) for groups in _combine(tied))
    return _result(record, ranks, paths, gap, histories)


def solve(data, target, price, bulk=False):
    """Return recovery record, absolute ACH gap and unscaled eligible history count."""
    menus = [recovery._words(block, data) for block in data['blocks']]
    damage, schedules = _schedules(menus, data['target'])
    implementation = _bulk if bulk else _general
    return implementation(data, target, price, menus, damage, schedules)

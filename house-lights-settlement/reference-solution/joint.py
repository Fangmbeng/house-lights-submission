"""Reconstruction of two incident dates under one allocation of votes."""
from collections import Counter, defaultdict
from itertools import product
from math import lcm, prod

import bank
import recovery


def _closed_path(menus, sequence, seal):
    index = 0
    result = []
    for row in menus:
        end = sequence.index(seal, index)
        part = sequence[index:end]
        result.append(next(j for j, w in enumerate(row) if w.sequence == part))
        index = end+1
    if index != len(sequence):
        raise ValueError("trailing symbols on closed date")
    return tuple(result)


def _symbol_sequence(menus, path, seal):
    return tuple(s for row, j in zip(menus, path) for s in row[j].sequence+(seal,))


def _small(data, menus, schedules, prices):
    best = None
    eligible = []
    for groups in schedules:
        for path in product(*groups):
            seq = _symbol_sequence(menus, path, len(data["owners"])-1)
            for prior, price in prices.items():
                distance = price(seq)
                if best is None or distance < best:
                    best = distance
                    eligible.clear()
                if distance == best:
                    eligible.append((prior, tuple((x,) for x in path), ((1,),)*len(path)))
    return eligible, None, None


def _large(data, menus, schedules, prices):
    tickets = data["records"]
    gross = [[sum(int(tickets[s][3*i+k][31:41]) for k, s in enumerate(word.sequence))
              for word in row] for i, row in enumerate(menus)]
    base = sum(map(min, gross))
    options = []
    possible = 0
    for groups in schedules:
        varying = [[row[j] for j in group] for row, group in zip(gross, groups)]
        minima = list(map(min, varying))
        shift = sum(minima)-base
        factors = tuple(tuple(v-m for v in row) for m, row in zip(minima, varying))
        reach = bank._reachable(factors)
        possible |= reach << shift
        options.append((groups, factors, shift, reach))

    distances = {path: bank._nearest(possible, base, 0, price) for path, price in prices.items()}
    best = min(x[0] for x in distances.values())
    allowed = {path: mask for path, (delta, mask) in distances.items() if delta == best}
    participants = []
    cache = {}
    for prior, opening_mask in allowed.items():
        for groups, factors, shift, reach in options:
            valid = reach & (opening_mask >> shift)
            if not valid:
                continue
            if valid == reach:
                size = prod(map(len, groups))
                counts = tuple((size//len(g),)*len(g) for g in groups)
            else:
                perms = [sorted(range(len(row)), key=row.__getitem__) for row in factors]
                canonical = tuple(tuple(row[j] for j in ids) for row, ids in zip(factors, perms))
                key = canonical, valid
                if key not in cache:
                    cache[key] = bank._tallies(canonical, valid)
                counts = []
                for order, values in zip(perms, cache[key]):
                    col = [0]*len(order)
                    for j, x in zip(order, values):
                        col[j] = x
                    counts.append(tuple(col))
            participants.append((prior, groups, counts))
    return participants, gross, allowed


def _statistics(data, menus, damage, votes, total):
    support, pairs, ranks = [], [], []
    for words, weights in zip(menus, votes):
        tally, edges, scores = recovery._rank(data, words, weights, total)
        support.append(tally)
        pairs.append(edges)
        ranks.append(scores)
    return dict(damage=damage, count=total, support=support, pairs=pairs), ranks


def _quality(path, ranks):
    risks, changes, order = [], 0, []
    for j, table in zip(path, ranks):
        profile, breaks, word = table[j]
        risks.extend(profile)
        changes += breaks
        order.extend(word)
    return sorted(risks, reverse=True), changes, order


def solve(closed_data, open_data, candidates, bulk):
    old = [recovery._words(b, closed_data) for b in closed_data["blocks"]]
    new = [recovery._words(b, open_data) for b in open_data["blocks"]]
    closed_damage = min(x[1] for x in candidates)
    prices = {}
    for seq, cost, price in candidates:
        if cost == closed_damage:
            path = _closed_path(old, tuple(seq), len(closed_data["owners"])-1)
            prices.setdefault(path, price)
    damage, schedules = bank._schedules(new, open_data["target"])
    method = _large if bulk else _small
    survivors, gross, masks = method(open_data, new, schedules, prices)

    sizes = Counter()
    classes = []
    for prior, groups, counts in survivors:
        schedule = (tuple(row[j].awards for row, j in zip(old, prior)),
                    tuple(row[group[0]].awards for row, group in zip(new, groups)))
        sizes[schedule] += sum(counts[0])
        classes.append(schedule)
    scale = lcm(*sizes.values())
    votes = len(sizes)*scale
    old_votes = [[0]*len(words) for words in old]
    new_votes = [[0]*len(words) for words in new]
    for (prior, groups, counts), schedule in zip(survivors, classes):
        each = scale//sizes[schedule]
        for row, j in zip(old_votes, prior):
            row[j] += each*sum(counts[0])
        for row, group, tally in zip(new_votes, groups, counts):
            for j, number in zip(group, tally):
                row[j] += each*number

    previous, left = _statistics(closed_data, old, closed_damage, old_votes, votes)
    current, right = _statistics(open_data, new, damage, new_votes, votes)
    least = None
    tied = defaultdict(list)
    for prior, groups, counts in survivors:
        representative = tuple(next(j for j, n in zip(group, tally) if n)
                               for group, tally in zip(groups, counts))
        risk = sorted(_quality(prior, left)[0] + _quality(representative, right)[0], reverse=True)
        if least is None or risk < least:
            least = risk
            tied.clear()
        if risk == least:
            tied[prior].append(groups)

    def refinements():
        for prior, options in tied.items():
            first = _quality(prior, left)
            if bulk:
                paths = (bank._best_path(new, g, gross, masks[prior], right) for g in bank._combine(options))
            else:
                paths = (tuple(col[0] for col in g) for g in options)
            for path in paths:
                second = _quality(path, right)
                yield first[1]+second[1], first[2], second[2], first, second

    _, _, _, c, o = min(refinements())
    for record, result in ((previous, c), (current, o)):
        record["risks"], record["breaks"], record["choice"] = result
    return previous, current, sum(sizes.values())

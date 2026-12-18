"""Two-terminal reconciliation. All amounts and scores are integers."""
from functools import lru_cache
from itertools import product
from math import lcm
from typing import NamedTuple


def _lane(lane, owner):
    """One prefix tree per lane, keyed by (gate, receipt) observations."""
    children, terminal, masks = [{}], [None], [0]
    for readings in product(*lane["frames"]):
        if any(not b["min"] <= sum(r["delta"] for r in readings[b["lo"]:b["hi"]+1]) <= b["max"]
               for b in lane["bands"]):
            continue
        costs = {s: 0 for s in lane["start"]}
        for reading in readings:
            nxt = {}
            for src, dst, weight in reading["links"]:
                if src in costs:
                    price = costs[src] + weight
                    if price < nxt.get(dst, 1000):
                        nxt[dst] = price
            costs = nxt
        cost = min((costs[s] for s in lane["end"] if s in costs), default=None)
        if cost is None:
            continue
        node = 0
        for reading in readings:
            gate, symbol = reading["gate"], reading["symbol"]
            if symbol == 0:
                continue
            bit = 1 << owner[symbol]
            if not gate and bit & masks[node]:
                # A local replay after a prior sighting in this lane cannot win.
                continue
            key = (gate, symbol)
            if key not in children[node]:
                children[node][key] = len(children)
                children.append({})
                terminal.append(None)
                masks.append(masks[node] | bit)
            node = children[node][key]
        if terminal[node] is None or cost < terminal[node]:
            terminal[node] = cost
    return children, terminal, masks


def _block(block, owner):
    left, lcost, lseen = _lane(block["left"], owner)
    right, rcost, rseen = _lane(block["right"], owner)

    @lru_cache(None)
    def merge(i, j):
        # The set already seen is fixed by the two consumed prefixes. Which
        # competing receipt won each claim depends on their interleaving.
        paid = lseen[i] | rseen[j]
        result = {}
        if lcost[i] is not None and rcost[j] is not None:
            result[()] = lcost[i] + rcost[j]

        def add(symbol, options):
            prefix = () if paid & (1 << owner[symbol]) else (symbol,)
            for tail, cost in options.items():
                word = prefix + tail
                if cost < result.get(word, 1000):
                    result[word] = cost

        for (gate, symbol), child in left[i].items():
            if not gate:
                add(symbol, merge(child, j))
            elif (gate, symbol) in right[j]:
                add(symbol, merge(child, right[j][gate, symbol]))
        for (gate, symbol), child in right[j].items():
            if not gate:
                add(symbol, merge(i, child))
        return result

    result = merge(0, 0)
    merge.cache_clear()
    return result


class _Word(NamedTuple):
    sequence: tuple
    damage: int
    amount: int
    lowest: int
    highest: int
    awards: tuple
    winners: tuple
    handoffs: tuple


def _words(block, data):
    limits = data["limits"]
    owner, prices = data["owners"], data["credits"]
    words = []
    for seq, cost in _block(block, owner).items():
        money = bottom = top = 0
        winners = [0] * data["claims"]
        for sym in seq:
            winners[owner[sym]] = sym
            money += prices[sym]
            bottom, top = min(bottom, money), max(top, money)
        lo, hi = limits[0] - bottom, limits[1] - top
        if lo <= hi:
            awards = tuple(prices[sym] for sym in winners)
            handoffs = tuple(zip((0,) + seq, seq + (0,)))
            words.append(_Word(seq, cost, money, lo, hi, awards, tuple(winners), handoffs))
    return words


def _groups(words, balance):
    """Opening credit fixes which orders stay inside the agreement."""
    result = {}
    for j, w in enumerate(words):
        if not w.lowest <= balance <= w.highest:
            continue
        closing = balance + w.amount
        old = result.get(closing)
        if old is None or w.damage < old[0]:
            result[closing] = w.damage, {w.awards: [j]}
        elif w.damage == old[0]:
            old[1].setdefault(w.awards, []).append(j)
    return result


def _prefixes(menus):
    # A given award schedule determines every inter-shift balance. Within
    # one such schedule all combinations of its admissible shift words are
    # possible. Their numbers multiply. LCM distributes over products of
    # two independent sets of positive integers.
    left = [{0: (0, 1, 1)}]
    transitions = []
    for words in menus:
        upcoming, edges = {}, {}
        for before, (cost, schedules, scale) in left[-1].items():
            edges[before] = row = {}
            for after, (local, groups) in _groups(words, before).items():
                row[after] = local, len(groups)
                loss = cost + local
                old = upcoming.get(after)
                if old is not None and loss > old[0]:
                    continue
                ways = schedules * len(groups)
                factor = scale * lcm(*(len(ids) for ids in groups.values()))
                if old is not None and loss == old[0]:
                    ways += old[1]
                    factor = lcm(factor, old[2])
                upcoming[after] = loss, ways, factor
        transitions.append(edges)
        left.append(upcoming)
    return left, transitions


def _suffixes(transitions, target):
    right = [{target: (0, 1)}]
    for edges in reversed(transitions):
        layer = {}
        for before, row in edges.items():
            for after, (damage, groups) in row.items():
                tail = right[-1].get(after)
                if tail is None:
                    continue
                score = damage + tail[0]
                ways = groups * tail[1]
                old = layer.get(before)
                if old is None or score < old[0]:
                    layer[before] = score, ways
                elif score == old[0]:
                    layer[before] = score, ways + old[1]
        right.append(layer)
    return right[::-1]


def _voting(words, prefixes, suffixes, damage, scale):
    vote = [0] * len(words)
    eligible = {}
    for before, (loss, prefix_count, _) in prefixes.items():
        for after, (local, groups) in _groups(words, before).items():
            suffix = suffixes.get(after)
            if suffix is None or loss + local + suffix[0] != damage:
                continue
            eligible[before, after] = indices = []
            for ids in groups.values():
                # Each completed schedule gives the same fraction of its
                # votes to each member of this particular shift group.
                weight = prefix_count * suffix[1] * (scale // len(ids))
                indices.extend(ids)
                for j in ids:
                    vote[j] += weight
    return vote, eligible


def _rank(data, words, votes, count):
    k, prices = data["claims"], data["credits"]
    m = len(prices) - 1
    support = [[0] * m for _ in range(k)]
    pairs = [[0] * m for _ in range(m)]
    for w, weight in zip(words, votes):
        if not weight:
            continue
        for slot, symbol in enumerate(w.winners):
            support[slot][symbol] += weight
        for a, b in w.handoffs:
            pairs[a][b] += weight
    costs = [[sum(weight * abs(prices[s] - prices[t]) for t, weight in enumerate(row))
              for s in range(m)] for row in support]
    all_edges = sum(map(sum, pairs))
    ranks = {}
    for j, (w, weight) in enumerate(zip(words, votes)):
        if not weight:
            continue
        risk = tuple(sorted((costs[c][s] for c, s in enumerate(w.winners)), reverse=True))
        shared = sum(pairs[a][b] for a, b in w.handoffs)
        breaks = all_edges + count * len(w.handoffs) - 2 * shared
        ranks[j] = risk, breaks, w.sequence + (m,)
    return support, pairs, ranks


def solve(data):
    menus = [_words(b, data) for b in data["blocks"]]
    target = data["target"]
    left, edges = _prefixes(menus)
    if target not in left[-1]:
        raise ValueError("no qualifying reconstruction")
    damage, schedules, scale = left[-1][target]
    count = schedules * scale
    right = _suffixes(edges, target)
    support, pairs = [], []
    best = {0: ((), 0, ())}
    for i, words in enumerate(menus):
        votes, eligible = _voting(words, left[i], right[i+1], damage, scale)
        row, matrix, ranks = _rank(data, words, votes, count)
        support.append(row)
        pairs.append(matrix)
        upcoming = {}
        # A common continuation preserves both sorted-risk order and sealed
        # lexical order, so one best prefix per closing balance suffices.
        for (before, after), ids in eligible.items():
            profile, loss, prefix = best[before]
            risk, breaks, word = min(ranks[j] for j in ids)
            rank = (tuple(sorted(profile + risk, reverse=True)), loss + breaks, prefix + word)
            if after not in upcoming or rank < upcoming[after]:
                upcoming[after] = rank
        best = upcoming
    risks, breaks, choice = best[target]
    return dict(damage=damage, count=count, support=support, pairs=pairs, choice=list(choice),
                risks=list(risks), breaks=breaks)

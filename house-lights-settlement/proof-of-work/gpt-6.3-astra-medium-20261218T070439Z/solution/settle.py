"""House Lights settlement and reconciliation entry point."""
import json
import sys
from collections import Counter, defaultdict
from functools import cache
from itertools import product, combinations
from math import lcm
from pathlib import Path

import gates
from finance import Night, Settlement, packed
from recovery import Journal


class Day:
    def __init__(self, path, late=None):
        self.night = Night(path)
        batches = json.loads((path/'GATES.JSON').read_text())['batches']
        self.original, self.scans = gates.process(batches)
        self.current = gates.process(batches + late)[0] if late else self.original
        recovery = path/'RECOVERY.JSON'
        self.j = Journal(json.loads(recovery.read_text())) if recovery.exists() else None
        self.closed = late is not None

    def run(self, path, opening, owner=None, correct=False, output=None):
        return Settlement(self.night, self.j.lines(path) if self.j else [], opening, owner,
                          self.current if correct else self.original, self.scans, self.closed, output)

    def close(self, path, opening, owner=None):
        actual = self.run(path, opening, owner)
        corrected = self.run(path, opening, owner, True) if self.original['refunds'] != self.current['refunds'] else actual
        postings = []
        balances = []
        for v in self.night.venues:
            cash, res, d = actual.carry.get(v, (0, 0, self.night.day))
            x, y, _ = corrected.carry.get(v, (0, 0, None))
            x += corrected.pay.get(v, 0) - actual.pay.get(v, 0)
            if (x, y) != (cash, res):
                postings.append([v, x - cash, y - res])
            if x or y:
                balances.append((v, x, y, d))
        return actual, tuple(balances), postings


def match(pattern, routing):
    return all(x == '?' or x == y for x, y in zip(pattern, routing))


def windows(spec, days, payments):
    options = []
    for start, end, route, amount in spec.get('windows', []):
        credits = [((i, v), x) for i in range(start, end + 1) for v, x in payments[i].items()
                 if match(route, days[i].night.venues[v][57:66])]
        choices = [(abs(amount - sum(x for _, x in subset)), {key for key, _ in subset})
                 for k in range(3) for subset in combinations(credits, k)]
        options.append(sorted(choices, key=lambda c:c[0]))
    if len(options) < 2:
        return tuple(o[0][0] for o in options)
    return min((max(a, b), min(a, b)) for a, s in options[0] for b, t in options[1] if not s & t)


def rank(days, paths):
    scores = [day.j.rank(path) for day, path in zip(days, paths) if day.j]
    return (tuple(sorted((x for r, _, _ in scores for x in r), reverse=True)),
            sum(b for _, b, _ in scores), tuple(c for _, _, c in scores))


def paired(spec, days):
    closed, today = days
    valid = []
    for p in closed.j.histories() if closed.j else [()]:
        actual, opening, posts = closed.close(p, closed.night.carry)
        if closed.j:
            sealed = dict(ach=[list(x) for x in sorted(actual.ach.items())],
                        cash=sum(x for x, _, _ in actual.carry.values()),
                        reserve=sum(y for _, y, _ in actual.carry.values()))
            if actual.pay != actual.ach or sealed != spec['sealed']:
                continue
        valid.append((closed.j.damage(p) if closed.j else 0, p, opening, posts, actual.ach))
    damage = min(v[0] for v in valid)
    valid = [v[1:] for v in valid if v[0] == damage]
    if spec['bulk']:
        from bulk import bulk
        return bulk(spec, days, valid, windows, rank)
    winners = []
    best = None
    paths = today.j.histories(True)
    for p, opening, posts, ach in valid:
        for q in paths:
            result = today.run(q, opening)
            gap = abs(result.credit - spec['bank'])
            if best and gap > best[0]:
                continue
            score = gap, windows(spec, days, [ach, result.ach])
            if best is None or score < best:
                winners = []
                best = score
            if score == best:
                schedule = tuple(day.j.schedule(path) for day, path in zip(days, (p, q)) if day.j)
                winners.append((schedule, p, q, opening, posts))
    counts = Counter(w[0] for w in winners)
    scale = lcm(*counts.values())
    for schedule, p, q, _, _ in winners:
        for day, path in zip(days, (p, q)):
            if day.j:
                day.j.add(path, scale//counts[schedule])
    for day in days:
        if day.j:
            day.j.score()
    _, p, q, opening, posts = min(winners, key=lambda w:rank(days, w[1:3]))
    return p, q, opening, posts, len(winners), best[1], []


def rolling(spec, days):
    refs = spec['references']
    returns = spec.get('returns', {})
    names = [[k for k, (d, _) in refs.items() if d == i] for i in range(len(days))]
    docs = [[] for day in days]
    for keys, x in spec['receipts']:
        docs[max(refs[k][0] for k in keys)].append((keys, x))

    def transitions(i, ach, previous):
        # Determinize the feasible references. Only amounts on this date
        # can still be used in a future document.
        choices = [[(v, x) for v, x in ach.items() if match(refs[k][1], days[i].night.venues[v][57:66])]
                 for k in names[i]]
        groups = defaultdict(set)
        for row in product(*choices):
            if len({v for v, x in row}) != len(row):
                continue
            values = tuple(x for v, x in row)
            owner = None
            for k, (v, x) in zip(names[i], row):
                if k in returns:
                    first = days[i + 1].night.returns[returns[k][0]]
                    if packed(first[20:25]) != x:
                        break
                    owner = v
            else:
                for prior in previous:
                    amounts = dict(zip(names[i - 1] + names[i] if i else names[i], prior + values))
                    if all(sum(amounts[k] for k in keys) == x for keys, x in docs[i]):
                        groups[owner].add(values)
                        break
        return [(v, frozenset(vals)) for v, vals in groups.items()]

    # Encode a joint schedule with one bit per date. Prefixes reaching
    # the same state have identical continuations, so only those with
    # minimum damage can contribute. Keep every tied incoming edge.
    root = (days[0].night.carry, None, frozenset([()]), 0)
    states = {root: (0, 1)}
    layers = []
    for i, day in enumerate(days):
        new = {}
        edges = []
        paths = day.j.histories()
        schedules = sorted(set(map(day.j.schedule, paths)))
        labels = {p: (schedules.index(day.j.schedule(p)), day.j.damage(p)) for p in paths}

        @cache
        def settle(opening, owner, path):
            if day.closed:
                actual, balances, posts = day.close(path, opening, owner)
            else:
                actual, balances, posts = day.run(path, opening, owner), (), []
            return actual.ach, balances, posts
        @cache
        def advance(opening, owner, prior, path):
            ach, balances, posts = settle(opening, owner, path)
            return transitions(i, ach, prior), balances, posts, abs(sum(ach.values()) - spec['bank'])
        for src, (damage, n) in states.items():
            opening, owner, prior, schedule = src
            for path in paths:
                options, balances, posts, gap = advance(opening, owner, prior, path)
                bit, increment = labels[path]
                cost = damage + increment
                for v, possible in options:
                    dest = (balances, v, possible if day.closed else gap, 2*schedule + bit)
                    if dest not in new or cost < new[dest][0]:
                        new[dest] = (cost, 0)
                    if cost == new[dest][0]:
                        new[dest] = (cost, new[dest][1] + n)
                        edges.append((src, dest, path, v, posts, n, cost))
        layers.append([e for e in edges if e[-1] == new[e[1]][0]])
        states = new
    best = min((cost, state[2]) for state, (cost, n) in states.items())
    counts = Counter()
    for state, (cost, n) in states.items():
        if (cost, state[2]) == best:
            counts[state[3]] += n
    scale = lcm(*counts.values())
    # Propagate vote weight backward. The number of prefixes reaching
    # an edge multiplies its suffix weight for this date's marginals.
    suffix = {s: (scale//counts[s[3]], (), 0, (), (), ()) for s, (cost, n) in states.items() if (cost, s[2]) == best}
    for day, edges in reversed(list(zip(days, layers))):
        live = [e for e in edges if e[1] in suffix]
        for src, dest, path, v, posts, n, cost in live:
            day.j.add(path, n*suffix[dest][0])
        day.j.score()
        prev = {}
        ranks = {path: day.j.rank(path) for path in {e[2] for e in live}}
        for src, dest, path, v, posts, n, cost in live:
            votes, r, b, c, owners, steps = suffix[dest]
            risk, br, choice = ranks[path]
            key = (tuple(sorted(r + risk, reverse=True)), br + b, (choice,) + c, ((v,) if v else ()) + owners)
            value = key + (((path, src[0], src[1], posts),) + steps,)
            if src in prev:
                votes += prev[src][0]
                if prev[src][1:5] < key:
                    value = prev[src][1:]
            prev[src] = (votes,) + value
        suffix = prev
    owners, steps = suffix[root][-2:]
    restored = list(zip(sorted(returns, key=lambda k:refs[k][0]), owners))
    return steps[-2][0], steps[-1][0], steps[-1][1], steps[-2][3], sum(counts.values()), (), restored


def main(source, out):
    def write(name, data):
        (out/(name + '.JSON')).write_text(gates.compact(data) + '\n')
    today = Day(source)
    write('GATES', today.current)
    recon = source/'RECONCILE.JSON'
    if not recon.exists():
        q = today.j.ordinary()
        today.run(q, today.night.carry, output=out)
    else:
        spec = json.loads(recon.read_text())
        if 'closes' in spec:
            days = [Day(source/'CLOSED'/f'{i:02}', c['late']) for i, c in enumerate(spec['closes'])] + [today]
            result = rolling(spec, days)
        else:
            days = [Day(source/'CLOSED', spec['late']), today]
            result = paired(spec, days)
        p, q, opening, posts, n, errors, restored = result
        owner = next((v for k, v in restored if spec['references'][k][0] == len(days) - 2), None)
        credit = today.run(q, opening, owner, output=out).credit
        report = dict(gap=abs(credit - spec['bank']), credit=credit, histories=n, postings=posts, closed=days[-2].current)
        if days[-2].j:
            report['closed_recovery'] = days[-2].j.report(p)
        if 'windows' in spec:
            report['window_errors'] = errors
        if 'returns' in spec:
            report['returns'] = restored
        write('RECONCILE', report)
    write('RECOVERY', today.j.report(q))


if __name__ == '__main__':
    if sys.argv[1] == 'gates':
        print(gates.compact(gates.live(Path(sys.argv[2]), json.load(sys.stdin))))
    else:
        main(*map(Path, sys.argv[1:]))

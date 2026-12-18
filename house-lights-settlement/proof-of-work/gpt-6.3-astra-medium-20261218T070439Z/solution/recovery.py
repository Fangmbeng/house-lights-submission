"""Journal reconstruction, exact schedule weighting and risk comparison."""
from collections import defaultdict, Counter
from functools import cache
from math import lcm
from itertools import accumulate

INF = 10**9


def journal(j):
    # A state records only running slip sums still needed by later frames.
    @cache
    def visit(i, state, sums):
        if i == len(j['frames']):
            return {(): 0} if state in j['end'] else {}
        paths = {}
        for r in j['frames'][i]:
            new = list(sums)
            for k, b in enumerate(j['bands']):
                if b['lo'] <= i <= b['hi']:
                    new[k] += r['delta']
                    if i == b['hi']:
                        if not b['min'] <= new[k] <= b['max']:
                            break
                        new[k] = 0
            else:
                for a, z, d in r['links']:
                    if state == a:
                        for tail, damage in visit(i + 1, z, tuple(new)).items():
                            path = ((r['symbol'], r['gate']),) + tail if r['symbol'] else tail
                            paths[path] = min(paths.get(path, INF), damage + d)
        return paths
    result = {}
    for s in j['start']:
        for path, d in visit(0, s, (0,)*len(j['bands'])).items():
            result[path] = min(result.get(path, INF), d)
    return result


def shift(block, owners):
    # Compact identical journal suffixes, moving their minimum damage to
    # the incoming edge so offsets do not prevent sharing.
    nodes = []
    ids = {}
    def build(paths):
        children = defaultdict(list)
        cost = min(d for path, d in paths)
        terminal = INF
        for path, d in paths:
            if path:
                children[path[0]].append((path[1:], d - cost))
            else:
                terminal = d - cost
        edges = tuple((s, g, *build(group)) for (s, g), group in sorted(children.items()))
        node = (terminal, edges)
        if node not in ids:
            ids[node] = len(nodes)
            nodes.append(node)
        return ids[node], cost

    @cache
    def merge(a, b, mask):
        left, la = nodes[a]
        right, rb = nodes[b]
        result = {(): left + right} if left + right < INF else {}

        def emit(s, x, y, d):
            bit = 1 << owners[s]
            for tail, cost in merge(x, y, mask | bit).items():
                seq = tail if mask & bit else (s,) + tail
                if cost + d < result.get(seq, INF):
                    result[seq] = cost + d

        for s, g, x, d in la:
            if not g:
                emit(s, x, b, d)
            else:
                for t, h, y, e in rb:
                    if g == h and s == t:
                        emit(s, x, y, d + e)
        for t, h, y, e in rb:
            if not h:
                emit(t, a, y, e)
        return result

    a, x = build(journal(block['left']).items())
    b, y = build(journal(block['right']).items())
    result = {seq: d + x + y for seq, d in merge(a, b, 0).items()}
    merge.cache_clear()
    return result


class Journal:
    def __init__(self, data):
        self.data = data
        self.k = data['claims']
        self.credits = data['credits']
        self.m = len(self.credits) - 1
        self.shifts = [shift(b, data['owners']) for b in data['blocks']]
        self.slots = {}
        self.awards = {}
        self.bounds = {}
        self.hands = {}
        self.weights = [Counter() for _ in self.shifts]
        for seq in set().union(*self.shifts):
            slots = [0]*self.k
            for s in seq:
                slots[data['owners'][s]] = s
            self.slots[seq] = slots
            self.awards[seq] = tuple(self.credits[s] for s in slots)
            totals = list(accumulate((self.credits[s] for s in seq), initial=0))
            self.bounds[seq] = data['limits'][0] - min(totals), data['limits'][1] - max(totals), totals[-1]
            self.hands[seq] = tuple(zip((0,) + seq, seq + (0,)))
        self.target = data['target']

    def graph(self):
        # Backward shortest paths on the bounded running-credit states.
        # Every order with a given award vector has the same next balance.
        best = {self.target: 0}
        layers = []
        for choices in reversed(self.shifts):
            layer = {}
            costs = {}
            for seq, d in choices.items():
                lo, hi, delta = self.bounds[seq]
                award = self.awards[seq]
                for end, tail in best.items():
                    start = end - delta
                    if lo <= start <= hi:
                        total = d + tail
                        if total < costs.get(start, INF):
                            costs[start] = total
                            layer[start] = {}
                        if total == costs[start]:
                            layer[start].setdefault(award, (end, []))[1].append(seq)
            best = costs
            layers.append(layer)
        return layers[::-1]

    def histories(self, minimum=False):
        graph = self.graph() if minimum else None
        @cache
        def paths(i, balance):
            if i == len(self.shifts):
                return [()] if balance == self.target else []
            result = []
            if minimum:
                for end, choices in graph[i].get(balance, {}).values():
                    for tail in paths(i + 1, end):
                        result.extend((s,) + tail for s in choices)
            else:
                for s in self.shifts[i]:
                    lo, hi, delta = self.bounds[s]
                    if lo <= balance <= hi:
                        result.extend((s,) + tail for tail in paths(i + 1, balance + delta))
            return result
        return paths(0, 0)

    def schedule(self, path):
        return tuple(self.awards[s] for s in path)

    def damage(self, path):
        return sum(row[s] for row, s in zip(self.shifts, path))

    def choice(self, path):
        return tuple(s for seq in path for s in seq + (self.m,))

    def lines(self, path):
        return [self.data['records'][s][i] for i, s in enumerate(self.choice(path))]

    def add(self, path, weight):
        for row, seq in zip(self.weights, path):
            row[seq] += weight

    def score(self):
        self.count = sum(self.weights[0].values())
        self.support = []
        self.pairs = []
        self.scores = []
        for weights in self.weights:
            support = [[0]*self.m for _ in range(self.k)]
            pairs = [[0]*self.m for _ in range(self.m)]
            for seq, w in weights.items():
                for row, s in zip(support, self.slots[seq]):
                    row[s] += w
                for a, b in self.hands[seq]:
                    pairs[a][b] += w
            risks = [[sum(abs(x - y)*w for y, w in zip(self.credits, row)) for x in self.credits] for row in support]
            base = sum(map(sum, pairs))
            scores = {}
            for seq in weights:
                profile = tuple(sorted((row[s] for row, s in zip(risks, self.slots[seq])), reverse=True))
                breaks = base + sum(self.count - 2*pairs[a][b] for a, b in self.hands[seq])
                scores[seq] = profile, breaks, seq + (self.m,)
            self.scores.append(scores)
            self.support.append(support)
            self.pairs.append(pairs)

    def rank(self, path):
        scores = [row[s] for row, s in zip(self.scores, path)]
        return tuple(sorted((x for r, _, _ in scores for x in r), reverse=True)), sum(b for _, b, _ in scores), self.choice(path)

    def report(self, path):
        risks, breaks, choice = self.rank(path)
        return dict(damage=self.damage(path), count=self.count, support=self.support, pairs=self.pairs,
                    choice=choice, risks=risks, breaks=breaks)

    def ordinary(self):
        layers = self.graph()
        # For a fixed schedule multiplicities multiply across shifts.
        # Propagate their LCM separately from the number of schedules.
        suffix = [{self.target: 1}]
        scale = {self.target: 1}
        for layer in reversed(layers):
            suffix.append({b: sum(suffix[-1][end] for end, _ in row.values()) for b, row in layer.items()})
            scale = {b: lcm(*(len(opts)*scale[end] for end, opts in row.values())) for b, row in layer.items()}
        prefix = {0: scale[0]}
        for i, layer in enumerate(layers):
            layers[i] = {b: layer[b] for b in prefix}
            new = Counter()
            for b, w in prefix.items():
                for end, opts in layer[b].values():
                    new[end] += w
                    share = w*suffix[-2 - i][end]//len(opts)
                    for s in opts:
                        self.weights[i][s] += share
            prefix = new
        self.score()
        best = {self.target: ((), 0, (), ())}
        for i in reversed(range(len(layers))):
            new = {}
            for b, row in layers[i].items():
                for end, opts in row.values():
                    if end not in best or opts[0] not in self.scores[i]:
                        continue
                    r, t, c, path = best[end]
                    s = min(opts, key=self.scores[i].get)
                    risk, br, seq = self.scores[i][s]
                    value = (tuple(sorted(r + risk, reverse=True)), t + br, seq + c, (s,) + path)
                    if b not in new or value < new[b]:
                        new[b] = value
            best = new
        return best[0][-1]

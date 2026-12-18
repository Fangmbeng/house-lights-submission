"""Recover distinct journal sequences and count their exact votes."""

from collections import defaultdict
from functools import lru_cache
from itertools import accumulate
from math import lcm


def readings(journal, owners):
    states = {(state, (), ()): 0 for state in journal["start"]}
    for index, frame in enumerate(journal["frames"]):
        links = defaultdict(dict)
        for reading in frame:
            symbol, gate, delta = reading["symbol"], reading["gate"], reading["delta"]
            for before, after, cost in reading["links"]:
                key = symbol, gate, delta, after
                links[before][key] = min(cost, links[before].get(key, cost))
        slips = [band for band in journal["bands"] if band["hi"] == index]
        next_states = {}
        for (state, receipts, deltas), damage in states.items():
            for (symbol, gate, delta, after), cost in links[state].items():
                new_deltas = deltas + (delta,)
                if any(not band["min"] <= sum(new_deltas[band["lo"]:]) <= band["max"]
                       for band in slips):
                    continue
                new_receipts = receipts
                if symbol and (gate or all(owners[old] != owners[symbol] for old, _ in receipts)):
                    new_receipts += ((symbol, gate),)
                key = after, new_receipts, new_deltas
                score = damage + cost
                next_states[key] = min(next_states.get(key, score), score)
        states = next_states
    paths = {}
    for (state, receipts, _), damage in states.items():
        if state in journal["end"]:
            paths[receipts] = min(paths.get(receipts, damage), damage)
    return paths


class Journal:
    def __init__(self, data):
        self.k = data["claims"]
        self.credits = data["credits"]
        self.m = len(self.credits) - 1
        self.low, self.high = data["limits"]
        self.target = data["target"]
        self.records = data["records"]
        owners = data["owners"]

        @lru_cache(maxsize=None)
        def merge(left, right, seen):
            if not left and not right:
                return frozenset([()])
            moves = []
            if left and left[0][1] == 0:
                moves.append((left[0][0], left[1:], right))
            if right and right[0][1] == 0:
                moves.append((right[0][0], left, right[1:]))
            if left and right and left[0] == right[0] and left[0][1]:
                moves.append((left[0][0], left[1:], right[1:]))
            results = set()
            for symbol, a, b in moves:
                bit = 1 << owners[symbol]
                suffixes = merge(a, b, seen | bit)
                if seen & bit:
                    results.update(suffixes)
                else:
                    results.update((symbol,) + tail for tail in suffixes)
            return frozenset(results)

        self.layers = []
        cached_layers = {}
        for block in data["blocks"]:
            block_key = repr(block)
            if block_key in cached_layers:
                self.layers.append(cached_layers[block_key])
                continue
            options = {}
            left, right = readings(block["left"], owners), readings(block["right"], owners)
            # Positive-gate receipts must match in their original order.
            right_groups = defaultdict(list)
            for path, cost in right.items():
                right_groups[tuple(receipt for receipt in path if receipt[1])].append((path, cost))
            for a, cost_a in left.items():
                for b, cost_b in right_groups[tuple(receipt for receipt in a if receipt[1])]:
                    cost = cost_a + cost_b
                    for symbols in merge(a, b, 0):
                        options[symbols] = min(options.get(symbols, cost), cost)
            merge.cache_clear()
            layer = []
            for symbols, cost in sorted(options.items()):
                slots = [0] * self.k
                for symbol in symbols:
                    slots[owners[symbol]] = symbol
                awards = tuple(self.credits[symbol] for symbol in slots)
                running = list(accumulate((self.credits[symbol] for symbol in symbols), initial=0))
                handoffs = tuple(zip((0,) + symbols, symbols + (0,)))
                layer.append(Option(symbols + (self.m,), tuple(slots), awards, handoffs, cost,
                                    running[-1], self.low - min(running), self.high - max(running)))
            self.layers.append(layer)
            cached_layers[block_key] = layer

    def rows(self, options):
        sequence = self.sequence(options)
        return [self.records[symbol][index] for index, symbol in enumerate(sequence)
                if self.records[symbol][index]]

    def sequence(self, options):
        return tuple(symbol for option in options for symbol in option.sequence)

    def all_histories(self):
        @lru_cache(maxsize=None)
        def successors(index, credit):
            if index == len(self.layers):
                return credit == self.target
            return tuple((option, credit + option.delta) for option in self.layers[index]
                         if option.low <= credit <= option.high
                         and successors(index + 1, credit + option.delta))

        def visit(index, credit, history):
            if index == len(self.layers):
                yield history
                return
            for option, end in successors(index, credit):
                yield from visit(index + 1, end, history + (option,))

        return visit(0, 0, ())

    def minimum_histories(self):
        graph = self.minimum_graph()

        def visit(index, credit, history):
            if index == len(graph):
                yield history
                return
            for end, options in graph[index].get(credit, ()):
                for option in options:
                    yield from visit(index + 1, end, history + (option,))

        return visit(0, 0, ())

    def minimum_graph(self):
        """Group minimum-damage edges by award vector at each start credit."""
        future = {self.target: 0}
        graph = []
        for layer in reversed(self.layers):
            groups = defaultdict(lambda: defaultdict(list))
            for option in layer:
                for credit in range(option.low, option.high + 1, 25):
                    end = credit + option.delta
                    if end in future:
                        groups[credit][option.awards].append((option.cost + future[end], end, option))
            edges = {}
            new_future = {}
            for credit, by_award in groups.items():
                best = min(row[0] for group in by_award.values() for row in group)
                edges[credit] = [(group[0][1], tuple(row[2] for row in group if row[0] == best))
                                 for group in by_award.values() if any(row[0] == best for row in group)]
                new_future[credit] = best
            graph.append(edges)
            future = new_future
        return list(reversed(graph))


class Option:
    __slots__ = ("sequence", "slots", "awards", "handoffs", "cost", "delta", "low", "high")

    def __init__(self, sequence, slots, awards, handoffs, cost, delta, low, high):
        self.sequence, self.slots, self.awards, self.handoffs = sequence, slots, awards, handoffs
        self.cost, self.delta, self.low, self.high = cost, delta, low, high


class Votes:
    def __init__(self, journals):
        self.layers = [(journal, layer) for journal in journals for layer in journal.layers]
        self.weights = [defaultdict(int) for _ in self.layers]
        self.count = 0

    def add(self, index, option, weight):
        self.weights[index][option] += weight

    def score(self):
        self.scores = []
        self.support = []
        self.pairs = []
        for (journal, layer), weights in zip(self.layers, self.weights):
            k, m = journal.k, journal.m
            support = [[0] * m for _ in range(k)]
            pairs = [[0] * m for _ in range(m)]
            handoff_votes = 0
            for option, weight in weights.items():
                for row, symbol in zip(support, option.slots):
                    row[symbol] += weight
                for a, b in option.handoffs:
                    pairs[a][b] += weight
                handoff_votes += len(option.handoffs) * weight
            self.support.append(support)
            self.pairs.append(pairs)
            risks = [{award: sum(weight * abs(award - journal.credits[symbol])
                                 for symbol, weight in enumerate(row) if weight)
                      for award in {option.awards[c] for option in layer}}
                     for c, row in enumerate(support)]
            self.scores.append({
                option: (tuple(risks[c][award] for c, award in enumerate(option.awards)),
                         handoff_votes + self.count * len(option.handoffs)
                         - 2 * sum(pairs[a][b] for a, b in option.handoffs))
                for option in weights
            })

    def records(self, histories):
        index = 0
        result = []
        for history in histories:
            end = index + len(history)
            risks, breaks = self.measure(history, index)
            result.append(dict(damage=sum(option.cost for option in history), count=self.count,
                               support=self.support[index:end], pairs=self.pairs[index:end],
                               choice=[symbol for option in history for symbol in option.sequence],
                               risks=sorted(risks, reverse=True), breaks=breaks))
            index = end
        return result

    def measure(self, options, start):
        risks = []
        breaks = 0
        for index, option in enumerate(options, start):
            values, penalty = self.scores[index][option]
            risks.extend(values)
            breaks += penalty
        return tuple(risks), breaks


def ordinary(journal):
    graph = journal.minimum_graph()
    # An award vector fixes the ending credit. Its history count therefore
    # factors into the numbers of permitted orders along its schedule.
    suffix = [{journal.target: (1, 1)}]
    for edges in reversed(graph):
        current = {}
        for credit, groups in edges.items():
            count, scale = 0, 1
            for end, options in groups:
                paths, multiple = suffix[-1][end]
                count += paths
                scale = lcm(scale, multiple * len(options))
            current[credit] = count, scale
        suffix.append(current)
    suffix.reverse()
    schedules, scale = suffix[0][0]
    votes = Votes([journal])
    votes.count = schedules * scale
    prefix = {0: 1}
    for index, edges in enumerate(graph):
        following = defaultdict(int)
        for credit, paths in prefix.items():
            for end, options in edges[credit]:
                following[end] += paths
                weight = paths * suffix[index + 1][end][0] * (scale // len(options))
                for option in options:
                    votes.add(index, option, weight)
        prefix = following
    votes.score()
    best = {journal.target: ((), 0, (), ())}
    for index in range(len(graph) - 1, -1, -1):
        selected = {}
        for start, groups in graph[index].items():
            candidates = []
            for end, options in groups:
                if end not in best:
                    continue
                risks, breaks, sequence, chosen = best[end]
                scoring = votes.scores[index]
                available = [option for option in options if option in scoring]
                if available:
                    option = min(available, key=lambda item: (scoring[item][1], item.sequence))
                    local_risks, local_breaks = scoring[option]
                    candidates.append((tuple(sorted(local_risks + risks, reverse=True)),
                                       local_breaks + breaks, option.sequence + sequence,
                                       (option,) + chosen))
            if candidates:
                selected[start] = min(candidates, key=lambda item: item[:3])
        best = selected
    history = best[0][3]
    return history, votes.records([history])[0]

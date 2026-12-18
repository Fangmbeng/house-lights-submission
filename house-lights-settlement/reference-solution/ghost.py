"""Nightly reconstruction and durable admission desk."""
from collections import deque
import fcntl
from heapq import heappop, heappush
import json
import os
from pathlib import Path


def _evidence(edges):
    """Return the lexicographically first minimum pair of disjoint approvals."""
    if (sum(a == 'ENTRY' for a, b in edges) < 2 or
            sum(b == 'GATE' for a, b in edges) < 2):
        return []
    names = sorted({x for edge in edges for x in edge} - {'ENTRY', 'GATE'})
    # Input and output halves of each department have a single shared unit
    # of capacity. GATE comes first because a proper prefix precedes a suffix.
    nodes = {s: 2*i+2 for i, s in enumerate(names)}
    nodes.update(ENTRY=0, GATE=1)
    n = 2 * len(names) + 2
    residual = [{} for _ in range(n)]
    followers = [[] for _ in range(n)]
    for u in range(2, n, 2):
        residual[u][u+1] = 0
    for a, b in edges:
        u, v = nodes[a], nodes[b]
        if u:
            u += 1
        residual[u][v] = 1
        followers[u].append(v)
    for row in followers:
        row.sort()

    # Each shortest augmentation reverses the traversed arcs. Capping the
    # distance labels at the sink keeps every reduced cost nonnegative.
    potential = [0]*n
    infinity = 10**6
    for _ in range(2):
        distance, previous = [infinity]*n, [-1]*n
        distance[0] = 0
        heap = [(0, 0)]
        while heap:
            d, u = heappop(heap)
            if u == 1:
                break
            if d != distance[u]:
                continue
            base = d + potential[u]
            for v, cost in residual[u].items():
                value = base + cost - potential[v]
                if value < distance[v]:
                    distance[v], previous[v] = value, u
                    heappush(heap, (value, v))
        else:
            return []
        cap = distance[1]
        for u, value in enumerate(distance):
            potential[u] += min(value, cap)
        v = 1
        while v:
            u = previous[v]
            residual[v][u] = -residual[u].pop(v)
            v = u

    # Equal-cost flows differ only by cycles of zero reduced cost. Fix one
    # outgoing link at a time, keeping prior choices unavailable for reversal.
    incoming = [set() for _ in range(n)]
    for u, arcs in enumerate(residual):
        for v, cost in arcs.items():
            if potential[u] + cost == potential[v]:
                incoming[v].add(u)

    fixed = set()
    result = []
    for _ in range(2):
        u, chain = 0, []
        while True:
            earlier = []
            for v in followers[u]:
                if v in fixed:
                    continue
                if v not in residual[u]:
                    break
                if u in incoming[v]:
                    earlier.append(v)
            else:
                raise AssertionError("incomplete flow")
            if earlier:
                # Which smaller heads have a residual path back to this tail?
                back = [-1]*n
                back[u] = u
                queue = deque([u])
                while queue and back[earlier[0]] == -1:
                    target = queue.popleft()
                    for src in incoming[target]:
                        if back[src] == -1:
                            back[src] = target
                            queue.append(src)
                for head in earlier:
                    if back[head] == -1:
                        continue
                    x, y = u, head
                    while True:
                        residual[y][x] = -residual[x].pop(y)
                        incoming[y].remove(x)
                        incoming[x].add(y)
                        if y == u:
                            break
                        x, y = y, back[y]
                    v = head
                    break
            incoming[u].discard(v)
            if v == 1:
                break
            fixed.add(v)
            chain.append(names[v//2-1])
            u = v+1
        result.append(chain)
    return result


class _Desk:
    def __init__(self, state=None):
        state = state or {}
        self.accepted = state.get("accepted", {})
        self.pending = state.get("pending", {})
        self.scans = state.get("scans", {})
        self.active = {p: set(map(tuple, row)) for p, row in state.get("active", {}).items()}
        self.cache = {}

    def state(self):
        return dict(accepted=self.accepted, pending=self.pending, scans=self.scans,
                    active={p: sorted(row) for p, row in self.active.items()})

    def evidence(self, p):
        key = tuple(sorted(self.active[p]))
        if key not in self.cache:
            self.cache[key] = _evidence(key)
        return self.cache[key]

    def submit(self, batch):
        key = batch["key"]
        version = len(self.accepted)
        if key in self.accepted:
            old, receipt = self.accepted[key]
            if old == batch:
                return receipt
            return dict(error="conflict", version=version)
        if batch["base"] != version:
            return dict(error="stale", version=version)
        rows = batch["scans"]
        fresh = {p for p, *_ in rows}
        if len(fresh) != len(rows) or not fresh.isdisjoint(self.scans):
            return dict(error="duplicate", version=version)

        touched = set()
        for p, a, b, lo, hi, flag in batch["edits"]:
            if p not in self.scans:
                self.pending.setdefault(p, []).append([a,b,lo,hi,flag])
            elif lo <= self.scans[p][0] < hi:
                touched.add(p)
                row = self.active[p]
                if flag:
                    row.add((a,b))
                else:
                    row.discard((a,b))

        changes = []
        for p in sorted(touched):
            before = self.scans[p][4]
            after = self.evidence(p)
            if before != after:
                self.scans[p][4] = after
                changes.append([p,before,after])

        admissions = []
        for p, minute, venue, cents in sorted(rows):
            row = self.active[p] = set()
            for a,b,lo,hi,flag in self.pending.pop(p, ()):
                if lo <= minute < hi:
                    if flag:
                        row.add((a,b))
                    else:
                        row.discard((a,b))
            evidence = self.evidence(p)
            self.scans[p] = [minute,venue,cents,evidence,evidence]
            admissions.append([p,evidence])
        receipt = dict(version=version+1, admissions=admissions, changes=changes)
        self.accepted[key] = [batch,receipt]
        return receipt

    def report(self, receipts=None):
        accepted = sorted((pair[1] for pair in self.accepted.values()), key=lambda r: r['version'])
        publications = [[r['version'], *change] for r in accepted for change in r['changes']]
        original, current, refunds = [], [], []
        for p, (_,venue,cents,first,last) in sorted(self.scans.items()):
            original.append([p,first])
            current.append([p,last])
            if first and not last:
                refunds.append([p,venue,cents])
        return dict(receipts=accepted if receipts is None else receipts, original=original,
                    current=current, publications=publications, refunds=refunds)


def solve(data):
    desk = _Desk()
    return desk.report([desk.submit(b) for b in data["batches"]])


def live(state_dir: Path, request: dict):
    """Publish a whole snapshot under an interprocess lock before replying."""
    fd = os.open(state_dir, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        path = state_dir / 'admissions.json'
        desk = _Desk(json.loads(path.read_bytes()) if path.exists() else None)
        if request.get('read') is True:
            return desk.report()
        before = len(desk.accepted)
        response = desk.submit(request)
        if len(desk.accepted) != before:
            tmp = state_dir / '.admissions.new'
            with tmp.open('wb') as dst:
                dst.write(json.dumps(desk.state(), separators=(',', ':')).encode('utf-8'))
                dst.flush()
                os.fsync(dst.fileno())
            os.replace(tmp, path)
            os.fsync(fd)
        return response
    finally:
        os.close(fd)

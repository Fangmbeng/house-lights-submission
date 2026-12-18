"""Approval evidence and atomic desk deliveries."""
import json
import os
from collections import defaultdict, deque
from functools import lru_cache
import fcntl


@lru_cache(2048)
def evidence(edges):
    # Split each department into two vertices with a unit capacity arc.
    adj = defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
    if len(adj['ENTRY']) < 2 or sum(b == 'GATE' for a, b in edges) < 2:
        return []
    for row in adj.values():
        row.sort(key=lambda b:(b != 'GATE', b))
    ids = {v: 2*i for i, v in enumerate(adj)}
    n = len(ids)*2 + 1
    arcs = [(ids[a] + 1, ids.get(b, n - 1)) for a, b in edges if b in ids or b == 'GATE']
    start = ids['ENTRY'] + 1

    # Unit-capacity residual network. Two shortest augmentations minimize
    # total links. The second set of distances also provides potentials
    # for finding every cost-neutral change to that flow.
    graph = [{} for _ in range(n)]
    for v in ids.values():
        graph[v][v + 1] = 0
    for a, b in arcs:
        graph[a][b] = 1

    def reverse(a, b):
        graph[b][a] = -graph[a].pop(b)

    for _ in range(2):
        dist = [999]*n
        parent = [None]*n
        dist[start] = 0
        queue = deque([start])
        while queue:
            a = queue.popleft()
            for b, w in graph[a].items():
                d = dist[a] + w
                if d < dist[b]:
                    dist[b] = d
                    parent[b] = a
                    queue.append(b)
        if dist[-1] == 999:
            return []
        b = n - 1
        while b != start:
            reverse(parent[b], b)
            b = parent[b]

    def lock(a, b):
        # An unused link belongs to another optimum iff it can complete
        # a zero reduced-cost cycle. Freeze each chosen prefix link.
        if b in graph[a]:
            if dist[a] + 1 != dist[b]:
                return False
            queue = deque([b])
            parent = {b: None}
            while queue and a not in parent:
                v = queue.popleft()
                for u, w in graph[v].items():
                    if u not in parent and dist[v] + w == dist[u]:
                        parent[u] = v
                        queue.append(u)
            if a not in parent:
                return False
            u = a
            while u != b:
                reverse(parent[u], u)
                u = parent[u]
            del graph[a][b]
        else:
            del graph[b][a]
        return True

    # Proper prefixes precede extensions, hence GATE is considered first.
    path = []
    a = 'ENTRY'
    while a != 'GATE':
        for b in adj[a]:
            if (b == 'GATE' or b in ids and b not in path) and lock(ids[a] + 1, ids.get(b, n - 1)):
                a = b
                if b != 'GATE':
                    path.append(b)
                break

    # With the first chain fixed, ordinary sorted BFS minimizes the second.
    queue = deque([('ENTRY', [])])
    seen = set(path)
    while queue:
        a, other = queue.popleft()
        for b in adj.get(a, ()):
            if b == 'GATE':
                return [path, other]
            if b not in seen:
                seen.add(b)
                queue.append((b, other + [b]))
    raise AssertionError('incomplete flow')


def process(batches):
    accepted = {}
    links = defaultdict(dict)
    scans = {}
    original = {}
    current = {}
    receipts = []
    publications = []
    for batch in batches:
        key = batch['key']
        version = len(accepted)
        new = {p: (m, v, c) for p, m, v, c in batch['scans']}
        if key in accepted:
            old, receipt = accepted[key]
            receipts.append(receipt if old == batch else dict(error='conflict', version=version))
        elif batch['base'] != version:
            receipts.append(dict(error='stale', version=version))
        elif len(new) != len(batch['scans']) or any(p in scans for p in new):
            receipts.append(dict(error='duplicate', version=version))
        else:
            touched = set(new)
            for p, a, b, l, h, on in batch['edits']:
                if p in scans and not l <= scans[p][0] < h:
                    continue
                mask = (1 << h) - (1 << l)
                row = links[p]
                old = row.get((a, b), 0)
                row[a, b] = old | mask if on else old & ~mask
                if p in scans:
                    touched.add(p)
            scans.update(new)
            admissions = []
            changes = []
            for p in sorted(touched):
                mask = 1 << scans[p][0]
                ev = evidence(frozenset(e for e, x in links[p].items() if x & mask))
                if p in new:
                    original[p] = ev
                    admissions.append([p, ev])
                elif current[p] != ev:
                    changes.append([p, current[p], ev])
                    publications.append([version + 1, p, current[p], ev])
                current[p] = ev
            receipt = dict(version=version + 1, admissions=admissions, changes=changes)
            accepted[key] = batch, receipt
            receipts.append(receipt)
    return dict(receipts=receipts, original=sorted(original.items()), current=sorted(current.items()),
                publications=publications, refunds=[[p, *scans[p][1:]] for p in sorted(scans)
                if original[p] and not current[p]]), scans


def compact(obj):
    return json.dumps(obj, separators=(',', ':'))


def live(directory, request):
    with (directory/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = directory/'accepted'
        batches = json.loads(state.read_text()) if state.exists() else []
        if request.get('read'):
            return process(batches)[0]
        batches.append(request)
        receipt = process(batches)[0]['receipts'][-1]
        if receipt['version'] == len(batches) and 'error' not in receipt:
            tmp = directory/'next'
            with tmp.open('w') as f:
                f.write(compact(batches))
                f.flush()
                os.fsync(f.fileno())
            tmp.replace(state)
        return receipt

"""Admission evidence and durable desk state."""

from collections import defaultdict, deque
from functools import lru_cache
import json
import sqlite3


def compact(value):
    return json.dumps(value, separators=(",", ":")) + "\n"


def approval_flow(links, starts, blocked):
    """Return minimum cost and used links for disjoint path completions."""
    graph = defaultdict(list)
    source, sink = ("", 0), ("GATE", 0)

    def edge(a, b, cost):
        forward = [b, cost, 1, len(graph[b])]
        reverse = [a, -cost, 0, len(graph[a])]
        graph[a].append(forward)
        graph[b].append(reverse)
        return forward

    nodes = {node for link in links for node in link} - blocked
    for node in nodes - {"ENTRY", "GATE"}:
        edge((node, 0), (node, 1), 0)
    originals = [(a, b, edge((a, 1), (b, 0), 1))
                 for a, b in links if a in nodes and b in nodes]
    for start in starts:
        edge(source, (start, int(start == "ENTRY")), 0)
    total = 0
    for _ in starts:
        queue = deque([source])
        queued = {source}
        distance = {source: 0}
        parent = {}
        while queue:
            a = queue.popleft()
            queued.remove(a)
            for index, (b, cost, capacity, _) in enumerate(graph[a]):
                score = distance[a] + cost
                if capacity and score < distance.get(b, 1000):
                    distance[b] = score
                    parent[b] = a, index
                    if b not in queued:
                        queue.append(b)
                        queued.add(b)
        if sink not in distance:
            return None, None
        total += distance[sink]
        b = sink
        while b != source:
            a, index = parent[b]
            item = graph[a][index]
            item[2] -= 1
            graph[b][item[3]][2] += 1
            b = a
    used = defaultdict(list)
    for a, b, item in originals:
        if item[2] == 0:
            used[a].append(b)
    return total, used


def flow_chain(used, node):
    chain = []
    while node != "GATE":
        chain.append(node)
        node = used[node][0]
    return chain


@lru_cache(maxsize=10000)
def evidence(links):
    neighbors = defaultdict(list)
    incoming = defaultdict(list)
    for a, b in links:
        neighbors[a].append(b)
        incoming[b].append(a)
    if len(neighbors["ENTRY"]) < 2 or len(incoming["GATE"]) < 2:
        return []
    best, used = approval_flow(links, ["ENTRY", "ENTRY"], set())
    if best is None:
        return []
    for adjacent in neighbors.values():
        adjacent.sort(key=lambda node: "" if node == "GATE" else node)

    witness = deque(min(flow_chain(used, node) for node in used["ENTRY"]) + ["GATE"])
    pair = []
    blocked = set()
    chain = []
    tail = "ENTRY"
    while tail != "GATE":
        known = witness.popleft()
        for node in neighbors[tail]:
            if node in blocked:
                continue
            if node == known:
                break
            if node == "GATE":
                cost = distances_to_gate(incoming, blocked).get("ENTRY")
                if cost == best - 1:
                    break
            else:
                cost, used = approval_flow(links, ["ENTRY", node], blocked)
                if cost == best - 1:
                    witness = deque(flow_chain(used, node)[1:] + ["GATE"])
                    break
        best -= 1
        if node != "GATE":
            chain.append(node)
            blocked.add(node)
        tail = node
    pair.append(chain)
    chain = []
    tail = "ENTRY"
    distances = distances_to_gate(incoming, blocked)
    while tail != "GATE":
        tail = next(node for node in neighbors[tail] if distances.get(node) == distances[tail] - 1)
        if tail != "GATE":
            chain.append(tail)
    pair.append(chain)
    return pair


def distances_to_gate(incoming, blocked):
    distances = {"GATE": 0}
    queue = deque(["GATE"])
    while queue:
        node = queue.popleft()
        for previous in incoming[node]:
            if previous not in distances and previous not in blocked:
                distances[previous] = distances[node] + 1
                queue.append(previous)
    return distances


class Desk:
    def __init__(self):
        self.links = defaultdict(dict)
        self.scans = {}
        self.original = {}
        self.current = {}
        self.accepted = {}
        self.publications = []
        self.receipts = []

    def evidence_at(self, name, minute):
        active = frozenset(link for link, mask in self.links[name].items()
                           if mask >> minute & 1)
        return evidence(active)

    def apply(self, batch, version=None):
        if version is None:
            version = len(self.accepted)
        key = batch["key"]
        if key in self.accepted:
            previous, receipt = self.accepted[key]
            if previous == batch:
                return receipt
            return dict(error="conflict", version=version)
        if batch["base"] != version:
            return dict(error="stale", version=version)
        scans = {scan[0]: scan[1:] for scan in batch["scans"]}
        if len(scans) != len(batch["scans"]) or self.scans.keys() & scans.keys():
            return dict(error="duplicate", version=version)
        touched = set()
        for name, start, end, lo, hi, enabled in batch["edits"]:
            link = start, end
            mask = ((1 << (hi - lo)) - 1) << lo
            old = self.links[name].get(link, 0)
            self.links[name][link] = old | mask if enabled else old & ~mask
            scan = self.scans.get(name)
            if scan and lo <= scan[0] < hi:
                touched.add(name)
        changes = []
        for name in sorted(touched):
            before = self.current[name]
            after = self.evidence_at(name, self.scans[name][0])
            if before != after:
                self.current[name] = after
                changes.append([name, before, after])
        admissions = []
        for name, scan in sorted(scans.items()):
            self.scans[name] = scan
            result = self.evidence_at(name, scan[0])
            self.original[name] = self.current[name] = result
            admissions.append([name, result])
        version += 1
        self.publications.extend([version, *change] for change in changes)
        receipt = dict(version=version, admissions=admissions, changes=changes)
        self.accepted[key] = batch, receipt
        return receipt

    def deliver(self, batches):
        self.receipts.extend(self.apply(batch) for batch in batches)

    def snapshot(self):
        return dict(receipts=self.receipts.copy(),
                    original=sorted(self.original.items()),
                    current=sorted(self.current.items()),
                    publications=self.publications.copy(),
                    refunds=[[name, *self.scans[name][1:]] for name in sorted(self.scans)
                             if self.original[name] and not self.current[name]])

    def refund_rows(self, date, owners):
        for name, venue, cents in self.snapshot()["refunds"]:
            hour, minute = divmod(self.scans[name][0], 60)
            yield f"G{name}{owners.get('T' + name, venue)}{date}{hour:02}{minute:02}R001-{cents:09}GP"


def live(directory, request):
    database = directory / "desk.sqlite"
    desk = Desk()
    reading = request == {"read": True}
    if reading and not database.exists():
        return desk.snapshot()
    with sqlite3.connect(database, timeout=5) as db:
        db.execute("BEGIN" if reading else "BEGIN IMMEDIATE")
        if reading:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'batches'").fetchone() is None:
                return desk.snapshot()
            desk.receipts = [json.loads(receipt) for receipt, in db.execute(
                "SELECT receipt FROM batches ORDER BY version")]
            for receipt in desk.receipts:
                desk.publications.extend([receipt["version"], *change] for change in receipt["changes"])
            for name, scan, original, current in db.execute(
                    "SELECT pass, scan, original, current FROM passes WHERE scan IS NOT NULL"):
                desk.scans[name] = json.loads(scan)
                desk.original[name] = json.loads(original)
                desk.current[name] = json.loads(current)
            return desk.snapshot()

        db.execute("""CREATE TABLE IF NOT EXISTS batches (
                      version INTEGER PRIMARY KEY, key TEXT UNIQUE, body TEXT, receipt TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS passes (
                      pass TEXT PRIMARY KEY, links TEXT, scan TEXT, original TEXT, current TEXT)""")
        version = db.execute("SELECT COALESCE(MAX(version), 0) FROM batches").fetchone()[0]
        prior = db.execute("SELECT body, receipt FROM batches WHERE key = ?",
                           (request["key"],)).fetchone()
        if prior is not None:
            return json.loads(prior[1]) if json.loads(prior[0]) == request else {
                "error": "conflict", "version": version}
        if request["base"] != version:
            return {"error": "stale", "version": version}
        affected = {row[0] for row in request["edits"] + request["scans"]}
        for name in affected:
            row = db.execute("SELECT links, scan, original, current FROM passes WHERE pass = ?",
                             (name,)).fetchone()
            if row is None:
                continue
            links, scan, original, current = row
            desk.links[name] = {(a, b): mask for a, b, mask in json.loads(links)}
            if scan is not None:
                desk.scans[name] = json.loads(scan)
                desk.original[name] = json.loads(original)
                desk.current[name] = json.loads(current)
        receipt = desk.apply(request, version)
        if "error" in receipt:
            return receipt
        db.executemany("INSERT OR REPLACE INTO passes VALUES (?, ?, ?, ?, ?)", [
            (name, compact([[a, b, mask] for (a, b), mask in desk.links[name].items()]),
             compact(desk.scans[name]) if name in desk.scans else None,
             compact(desk.original.get(name)), compact(desk.current.get(name)))
            for name in affected
        ])
        db.execute("INSERT INTO batches VALUES (?, ?, ?, ?)",
                   (version + 1, request["key"], compact(request), compact(receipt)))
        return receipt

"""Execute independent live-desk transcripts against the submitted command."""
from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import _sandbox


SECONDS = 5
CAP = 16 * 1024**2
READ = {"read": True}


class Failure(Exception):
    pass


def _require(condition, reason):
    if not condition:
        raise Failure(reason)


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def _invalid_number(_):
    raise Failure("non-integer response number")


def _decode(raw):
    try:
        val = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                         parse_float=_invalid_number, parse_constant=_invalid_number)
    except (ValueError, RecursionError, OverflowError):
        raise Failure("expected exactly one UTF-8 JSON object") from None
    _require(type(val) is dict, "response is not an object")
    return val


def _same(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is dict:
        return (actual.keys() == expected.keys()
                and all(_same(actual[k], v) for k, v in expected.items()))
    if type(expected) is list:
        return (len(actual) == len(expected)
                and all(_same(a, b) for a, b in zip(actual, expected)))
    return actual == expected


def _kill(child):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        if sys.platform.startswith("linux"):
            raise
        child.kill()


class Desk:
    def __init__(self, root, workspace, uid):
        self.work = root / "work"
        home = root / "home"
        self.rooms = (root / "a" / "state", root / "b" / "state")
        shutil.copytree(workspace, self.work, ignore=shutil.ignore_patterns("__pycache__", ".git", "*.pyc"))
        home.mkdir()
        for room in self.rooms:
            room.mkdir(parents=True, mode=0o700)
        self.uid = uid
        _sandbox.hand_over(root, uid)
        self.credentials = _sandbox.credentials(uid)
        self.limits = _sandbox.limiter(uid)
        self.env = _sandbox.environment(home)
        self.calls = 0

    def send(self, *jobs, stop=None):
        """Launch both commands before releasing either request. No shared response files."""
        self.calls += len(jobs)
        payloads = [(req if isinstance(req, bytes) else json.dumps(req).encode()) + b"\n"
                    for room, req in jobs]
        children, deadlines = [], []
        replies = [bytearray() for _ in jobs]
        interrupt_at = None
        with selectors.DefaultSelector() as events:
            try:
                for i, (room, _) in enumerate(jobs):
                    deadlines.append(time.monotonic() + SECONDS)
                    child = subprocess.Popen(
                        [sys.executable, "settle.py", "gates", str(self.rooms[room])],
                        cwd=self.work, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, bufsize=0, preexec_fn=self.limits,
                        start_new_session=True, **self.credentials,
                    )
                    children.append(child)
                    for stream, flag in ((child.stdin, selectors.EVENT_WRITE),
                                         (child.stdout, selectors.EVENT_READ)):
                        os.set_blocking(stream.fileno(), False)
                        events.register(stream, flag, i)
                pending = set(range(len(children)))
                while pending:
                    now = time.monotonic()
                    deadline = min(deadlines[i] for i in pending)
                    _require(now < deadline, "live invocation exceeded five seconds")
                    if interrupt_at is not None:
                        if now >= interrupt_at:
                            _kill(children[0])
                            return [None]
                        deadline = min(deadline, interrupt_at)
                    for key, mask in events.select(max(0, deadline - now)):
                        stream, i = key.fileobj, key.data
                        if mask & selectors.EVENT_WRITE:
                            try:
                                count = os.write(key.fd, payloads[i][:32768])
                            except BlockingIOError:
                                continue
                            except BrokenPipeError:
                                raise Failure("command closed input before request was sent") from None
                            payloads[i] = payloads[i][count:]
                            if not payloads[i]:
                                events.unregister(stream)
                                stream.close()
                                if stop == "during":
                                    interrupt_at = time.monotonic() + 0.002
                            continue
                        try:
                            chunk = os.read(key.fd, 65536)
                        except BlockingIOError:
                            continue
                        if chunk:
                            replies[i].extend(chunk)
                            _require(len(replies[i]) <= CAP, "response exceeded 16 MiB")
                            if stop and replies[i].rstrip().endswith(b"}"):
                                try:
                                    message = _decode(replies[i])
                                except Failure:
                                    continue
                                _kill(children[i])
                                return [message]
                        else:
                            events.unregister(stream)
                            stream.close()
                            pending.remove(i)
                for i, child in enumerate(children):
                    try:
                        status = child.wait(timeout=max(0, deadlines[i] - time.monotonic()))
                    except subprocess.TimeoutExpired:
                        raise Failure("live invocation exceeded five seconds") from None
                    _require(status == 0, f"unexpected command exit {status}")
                return [_decode(raw) for raw in replies]
            finally:
                for child in children:
                    _kill(child)
                    child.stdin.close()
                    child.stdout.close()
                    child.wait(timeout=0.5)

    def expect(self, request, expected, room=0):
        got, = self.send((room, request))
        _require(_same(got, expected), f"response {self.calls} differs from expected receipt or snapshot")


def _batch(key, base, edits=(), scans=()):
    return dict(key=key, base=base, edits=list(edits), scans=list(scans))


def _receipt(version, admissions=(), changes=()):
    return dict(version=version, admissions=list(admissions), changes=list(changes))


def _view(receipts=(), original=(), current=(), publications=(), refunds=()):
    return dict(receipts=list(receipts), original=list(original), current=list(current),
                publications=list(publications), refunds=list(refunds))


def _error(label, version):
    return {"error": label, "version": version}


P, Q, R, S = "ONE000001", "ONE000002", "ONE000003", "ONE000004"
HALL, CLUB = "V0101", "V0104"
AB = [["A"], ["B"]]
AC = [["A"], ["C"]]


def _edges(ticket, *edges):
    return [[ticket, a, b, 0, 1440, 1] for a, b in edges]


def _two(ticket):
    return _edges(ticket, ("ENTRY", "A"), ("A", "GATE"), ("ENTRY", "B"), ("B", "GATE"))


def _versions(desk):
    desk.expect(READ, _view())
    desk.expect(_batch("OPEN", 0), _receipt(1))
    desk.expect(READ, _view([_receipt(1)]))
    desk.expect(_batch("EMPTY", 1), _receipt(2))
    desk.expect(READ, _view([_receipt(1), _receipt(2)]))


def _paths(desk):
    crossings = _edges(P, ("ENTRY", "B"), ("ENTRY", "A"), ("A", "K"), ("A", "M"),
                       ("B", "K"), ("K", "GATE"), ("M", "GATE"), ("M", "A"))
    bottleneck = _edges(Q, ("ENTRY", "A"), ("ENTRY", "B"), ("A", "K"), ("B", "K"),
                        ("K", "Z"), ("K", "Y"), ("Y", "GATE"), ("Z", "GATE"))
    tie = _edges(R, ("ENTRY", "A2"), ("A2", "GATE"), ("ENTRY", "A10"), ("A10", "GATE"),
                 ("ENTRY", "A"), ("A", "GATE"))
    shorter = _edges(S, ("ENTRY", "A"), ("A", "Y"), ("Y", "GATE"),
                     ("ENTRY", "B"), ("B", "GATE"), ("ENTRY", "C"), ("C", "GATE"))
    scans = [[S, 90, CLUB, 543], [Q, 702, HALL, 412], [R, 1, CLUB, 1], [P, 30, HALL, 99]]
    desk.expect(_batch("GUESTS", 0, crossings + bottleneck + tie + shorter, scans),
                _receipt(1, [[P, [["A", "M"], ["B", "K"]]], [Q, []],
                             [R, [["A"], ["A10"]]], [S, [["B"], ["C"]]]]))


def _minutes(desk):
    desk.expect(_batch("PROGRAM", 0, _two(P) + _two(Q) + _two(R)), _receipt(1))
    edits = [[P, "A", "GATE", 0, 1, 0], [Q, "A", "GATE", 0, 1439, 0],
             [R, "B", "GATE", 50, 65, 0], [R, "B", "GATE", 60, 61, 1]]
    scans = [[P, 0, HALL, 1], [Q, 1439, HALL, 9999999], [R, 60, HALL, 20]]
    desk.expect(_batch("ARRIVAL", 1, edits, scans), _receipt(2, [[P, []], [Q, AB], [R, AB]]))
    desk.expect(_batch("CLOSE", 2, [[R, "A", "GATE", 60, 61, 0],
                                     [R, "A", "GATE", 60, 61, 1],
                                     [Q, "A", "GATE", 1439, 1440, 0]]),
                _receipt(3, changes=[[Q, AB, []]]))


def _priority(desk):
    first = [P, 10, HALL, 111]
    second = [Q, 20, CLUB, 222]
    desk.expect(_batch("USED", 0, scans=[first]), _receipt(1, [[P, []]]))
    desk.expect(_batch("USED", 0, scans=[first, second]), _error("conflict", 1))
    desk.expect(_batch("NEXT", 0, _two(Q), [first, second]), _error("stale", 1))
    desk.expect(_batch("NEXT", 1, _two(Q), [second, first]), _error("duplicate", 1))
    desk.expect(_batch("NEXT", 1, _two(Q), [second, [Q, 21, HALL, 1]]), _error("duplicate", 1))
    desk.expect(_batch("NEXT", 1, scans=[second]), _receipt(2, [[Q, []]]))


def _retries(desk):
    initial = _batch("ARRIVE", 0, _two(P), [[P, 400, HALL, 1299]])
    revoke = _batch("REVOKE", 1, [[P, "B", "GATE", 400, 401, 0]])
    desk.expect(initial, _receipt(1, [[P, AB]]))
    desk.expect(revoke, _receipt(2, changes=[[P, AB, []]]))
    desk.expect(_batch("RESTORE", 2, _two(P)), _receipt(3, changes=[[P, [], AB]]))
    rearranged = json.dumps(dict(reversed(list(initial.items()))), indent=2).encode()
    desk.expect(rearranged, _receipt(1, [[P, AB]]))
    desk.expect(revoke, _receipt(2, changes=[[P, AB, []]]))
    desk.expect({**initial, "edits": initial["edits"][::-1]}, _error("conflict", 3))


def _publications(desk):
    scans = [[R, 110, HALL, 7], [Q, 10, CLUB, 1500], [P, 45, HALL, 6300]]
    original = [[P, AB], [Q, AB], [R, []]]
    admit = _receipt(1, original)
    revise = _receipt(2, changes=[[P, AB, AC], [Q, AB, []], [R, [], AB]])
    reset = _receipt(3, changes=[[P, AC, []], [Q, [], AB], [R, AB, []]])
    desk.expect(_batch("SAT", 0, _two(P) + _two(Q), scans), admit)
    review = _batch("SUN", 1, _two(R) + [[Q, "A", "GATE", 10, 11, 0],
                    [P, "B", "GATE", 45, 46, 0]] + _edges(P, ("ENTRY", "C"), ("C", "GATE")))
    desk.expect(review, revise)
    desk.expect(_batch("MON", 2, [[R, "B", "GATE", 110, 111, 0],
                                   [Q, "A", "GATE", 10, 11, 1],
                                   [P, "A", "GATE", 45, 46, 0]]), reset)
    desk.expect(review, revise)
    desk.expect(READ, _view([admit, revise, reset], original, [[P, []], [Q, AB], [R, []]],
                            [[2, P, AB, AC], [2, Q, AB, []], [2, R, [], AB],
                             [3, P, AC, []], [3, Q, [], AB], [3, R, AB, []]], [[P, HALL, 6300]]))


def _directories(desk):
    a = _batch("START", 0, _two(P), [[P, 30, HALL, 100]])
    b = _batch("START", 0, scans=[[P, 31, CLUB, 200]])
    ra, rb = _receipt(1, [[P, AB]]), _receipt(1, [[P, []]])
    desk.expect(a, ra)
    desk.expect(b, rb, room=1)
    desk.expect(READ, _view([ra], [[P, AB]], [[P, AB]]))
    desk.expect(READ, _view([rb], [[P, []]], [[P, []]]), room=1)


def _race(desk):
    left = _batch("EAST", 0, _two(P), [[P, 8, HALL, 250]])
    right = _batch("WEST", 0, scans=[[P, 9, CLUB, 350]])
    replies = desk.send((0, left), (0, right))
    if _same(replies, [_receipt(1, [[P, AB]]), _error("stale", 1)]):
        loser = "WEST"
    elif _same(replies, [_error("stale", 1), _receipt(1, [[P, []]])]):
        loser = "EAST"
    else:
        raise Failure("two competing scans did not produce a single winner and a stale request")
    desk.expect(_batch(loser, 1, scans=[[Q, 9, CLUB, 350]]), _receipt(2, [[Q, []]]))


def _same_key(desk):
    sale = _batch("DOOR", 0, _two(P), [[P, 88, HALL, 2000]])
    first = _receipt(1, [[P, AB]])
    _require(_same(desk.send((0, sale), (0, sale)), [first, first]),
             "simultaneous identical deliveries did not return the same receipt")
    a = _batch("REVIEW", 1, [[P, "A", "GATE", 88, 89, 0]])
    b = _batch("REVIEW", 1)
    revoked = _receipt(2, changes=[[P, AB, []]])
    unchanged = _receipt(2)
    race = desk.send((0, a), (0, b))
    if _same(race, [revoked, _error("conflict", 2)]):
        final = _view([first, revoked], [[P, AB]], [[P, []]], [[2, P, AB, []]], [[P, HALL, 2000]])
    elif _same(race, [_error("conflict", 2), unchanged]):
        final = _view([first, unchanged], [[P, AB]], [[P, AB]])
    else:
        raise Failure("different simultaneous deliveries with one key did not yield one conflict")
    desk.expect(READ, final)


def _snapshot(desk):
    guests = [f"ROW{i:06d}" for i in range(128)]
    scans = [[p, 135, HALL, 1975] for p in reversed(guests)]
    admit = _batch("SEATS", 0, [e for p in guests for e in _two(p)], scans)
    cancel = _batch("CANCEL", 1, [[p, "B", "GATE", 135, 136, 0] for p in reversed(guests)])
    original = [[p, AB] for p in guests]
    first = _receipt(1, original)
    second = _receipt(2, changes=[[p, AB, []] for p in guests])
    before = _view([first], original, original)
    after = _view([first, second], original, [[p, []] for p in guests],
                  [[2, p, AB, []] for p in guests], [[p, HALL, 1975] for p in guests])
    desk.expect(admit, first)
    write, read = desk.send((0, cancel), (0, READ))
    _require(_same(write, second), "incorrect correction receipt during concurrent read")
    _require(_same(read, before) or _same(read, after), "concurrent read is not a complete snapshot")
    desk.expect(READ, after)


def _lost(desk):
    first = _receipt(1, [[P, AB]])
    desk.expect(_batch("PREPAID", 0, _two(P), [[P, 650, CLUB, 8999]]), first)
    release = _batch("RETURN", 1, [[P, "B", "GATE", 600, 700, 0]])
    second = _receipt(2, changes=[[P, AB, []]])
    response, = desk.send((0, release), stop="after")
    _require(_same(response, second), "unexpected response at the interrupted handoff")
    final = _view([first, second], [[P, AB]], [[P, []]], [[2, P, AB, []]], [[P, CLUB, 8999]])
    desk.expect(READ, final)
    desk.expect(release, second)
    desk.expect(READ, final)


def _interrupt(desk):
    initial = [f"GRP{i:06d}" for i in range(48)]
    original = [[p, AB] for p in initial]
    start = _batch("TRIP", 0, [e for p in initial for e in _two(p)],
                   [[p, 515, HALL, 3400] for p in initial])
    first = _receipt(1, original)
    desk.expect(start, first)
    edits = _two(R)
    for p in reversed(initial):
        edits.extend([[p, "A", "GATE", 60 * h, 60 * (h + 1), h % 2] for h in range(24)])
    edits.extend(_two(Q))
    correction = _batch("AMEND", 1, edits, [[Q, 40, CLUB, 500]])
    second = _receipt(2, [[Q, AB]], [[p, AB, []] for p in initial])
    before = _view([first], original, original)
    after = _view([first, second], original + [[Q, AB]], [[p, []] for p in initial] + [[Q, AB]],
                  [[2, p, AB, []] for p in initial], [[p, HALL, 3400] for p in initial])
    reply, = desk.send((0, correction), stop="during")
    seen, = desk.send((0, READ))
    if reply is not None:
        _require(_same(reply, second) and _same(seen, after), "visible response did not survive termination")
    if _same(seen, before):
        desk.expect(_batch("AMEND", 1, scans=[[R, 40, CLUB, 500]]), _receipt(2, [[R, []]]))
    elif _same(seen, after):
        desk.expect(correction, second)
        desk.expect(_batch("ARRIVE", 2, scans=[[R, 40, CLUB, 500]]), _receipt(3, [[R, AB]]))
    else:
        raise Failure("termination left a partial receipt, publication, admission or refund")


CASES = (
    ("versions", "Empty snapshots, reads and no-effect versions", _versions),
    ("paths", "Department-disjoint approvals, ambiguous paths and shortest evidence", _paths),
    ("minutes", "Minute boundaries and last accepted settings", _minutes),
    ("priority", "Error precedence, atomic rejection and reusable keys", _priority),
    ("retry", "Original receipts after later corrections and reordered JSON keys", _retries),
    ("publish", "Ordered publications, reinstatement and refund ownership", _publications),
    ("directories", "Independent directories with matching keys and passes", _directories),
    ("race", "Simultaneous scans with different keys and the same base", _race),
    ("same-key", "Concurrent retries and conflicting requests sharing a key", _same_key),
    ("snapshot", "A read racing a group cancellation observes a whole version", _snapshot),
    ("lost", "Durability at response time and exactly one publication on redelivery", _lost),
    ("interrupt", "Whole-batch survival or rollback after an interrupted update", _interrupt),
)
TESTS = {f"gate-live-{label}": (title, 0.22) for label, title, _ in CASES}


def run(workspace: Path, scratch: Path, check) -> None:
    separate = _sandbox.enabled()
    if separate:
        scratch.chmod(0o711)
    if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in workspace.rglob("*")):
        for test_id in TESTS:
            check(test_id, False, "workspace contains links or special files")
        return
    for i, (label, title, exercise) in enumerate(CASES):
        test_id = f"gate-live-{label}"
        uid = _sandbox.identity(_sandbox.LIVE_BASE, i, separate)
        try:
            with tempfile.TemporaryDirectory(dir=scratch) as folder:
                try:
                    desk = Desk(Path(folder), workspace, uid)
                    exercise(desk)
                finally:
                    _sandbox.reap(uid)
        except Failure as exc:
            check(test_id, False, str(exc))
        except (OSError, subprocess.SubprocessError, ValueError, OverflowError, RecursionError) as exc:
            check(test_id, False, f"unable to complete live desk request ({type(exc).__name__})")
        else:
            check(test_id, True, f"{title} verified across {desk.calls} invocations")

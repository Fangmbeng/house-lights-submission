"""Compare each night's settlement, recovery and admissions files against private captures."""
from __future__ import annotations

import gzip
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import _sandbox

NIGHTS = Path(__file__).resolve().parent / "nights"
GRADED = tuple(f"h{i:02d}" for i in range(1, 13))
LARGE = ("l01", "l02")
JOINT = tuple(f"j{i:02d}" for i in range(1, 11)) + tuple(f"t{i:02d}" for i in range(1, 5))
WINDOWS = ("b21", "b28", "b29") + tuple(n for n in JOINT if n not in ("j03", "j07"))
SERIES = tuple(f"s{i:02d}" for i in range(1,14))
UNIDENTIFIED = tuple(f"r{i:02d}" for i in range(1,11)) + ("r21","r22","r23")
ROLLING = SERIES + UNIDENTIFIED
PAIRED = ("b06", "b07", "b21", "b28", "b29") + JOINT + ROLLING
OUTPUT_FILES = (
    ("STMT.RPT", "statement", None),
    ("EXCEPT.RPT", "exceptions report", None),
    ("GLINTF.DAT", "ledger interface", None),
    ("PAYOUT.ACH", "payout file", None),
    ("CARRY.NEW", "balances carried forward", None),
)
SECONDS = 30
TESTS = {}
REPORT = "RECOVERY.JSON"
CATEGORIES = {
    "damage": ("damage",),
    "count": ("count",),
    "support": ("support",),
    "pairs": ("pairs",),
    "choice": ("choice",),
    "risks": ("risks",),
    "breaks": ("breaks",),
}
GATES = "GATES.JSON"
GATE_POINTS = ("receipts", "original", "current", "publications", "refunds")
BANK = "RECONCILE.JSON"
def category_weight(label, weight):
    hundredths = round(100*weight)
    if label == "damage":
        return (hundredths//2)/100
    if label == "count":
        return (hundredths-hundredths//2)/100
    return weight


def bank_points(night):
    if night in ROLLING:
        if night in UNIDENTIFIED:
            result = dict(gap=.08, histories=.20, credit=.09, postings=.18, closed=.08, returns=.75)
            if night in ("r21","r22","r23"):
                result.update(histories=.30, returns=.95)
            weight = .06
        else:
            result = dict(gap=.08, histories=.15, credit=.08, postings=.15, closed=.06)
            if night == "s13":
                result.update(histories=.12,returns=.03)
            weight = .04
        result.update({"prior_" + k: category_weight(k,weight) for k in CATEGORIES})
        return result
    if night in JOINT:
        result = dict(gap=.03, histories=.06, credit=.03, postings=.06, closed=.03)
        result.update({"prior_" + k: category_weight(k,.02) for k in CATEGORIES})
    else:
        result = dict(gap=.03, histories=.05, credit=.03, postings=.08, closed=.04)
    if night in WINDOWS:
        result.update(window_errors=.03, histories=round(result["histories"]-.03,2))
    return result


for night in GRADED + LARGE + PAIRED:
    if night in UNIDENTIFIED:
        file_points, recovery_points, gate_points = .30, .06, .02
    elif night in SERIES:
        file_points, recovery_points, gate_points = .18, .04, .02
    elif night in JOINT:
        file_points, recovery_points, gate_points = .06, .02, .01
    elif night in PAIRED:
        file_points, recovery_points, gate_points = .04, .02, .01
    elif night in LARGE:
        file_points, recovery_points, gate_points = .18, .05, .06
    else:
        file_points, recovery_points, gate_points = .04, .03, .01
    prefix = f"night {night}"
    if night in LARGE:
        prefix += " at 200,000 intact transactions"
    for name, title, _ in OUTPUT_FILES:
        TESTS[f"{night}-{name.split('.')[0].lower()}"] = (
            f"{prefix}: {title} matches the batch", file_points)
    for label, keys in CATEGORIES.items():
        TESTS[f"{night}-{label}"] = (f"{prefix}: recovery {', '.join(keys)}", category_weight(label,recovery_points))
    for label in GATE_POINTS:
        TESTS[f"{night}-{label}"] = (f"{prefix}: open admissions {label}", gate_points)
    if night in PAIRED:
        for label, weight in bank_points(night).items():
            TESTS[f"{night}-{label}"] = (f"{prefix}: reconciliation {label}", weight)


def _stage_inputs(night: str, dest: Path) -> None:
    dest.mkdir()
    for path in sorted((NIGHTS / night / "in").iterdir()):
        if path.name == "CLOSED":
            shutil.copytree(path, dest / "CLOSED")
        elif path.suffix == ".gz":
            with gzip.open(path, "rb") as src, (dest / path.stem).open("xb") as out:
                shutil.copyfileobj(src, out)
        elif path.suffix in (".DAT", ".JSON"):
            shutil.copyfile(path, dest / path.name)


def _expected(night: str, name: str) -> bytes:
    plain = NIGHTS / night / "expected" / name
    if plain.exists():
        return plain.read_bytes()
    with gzip.open(plain.with_name(name + ".gz"), "rb") as src:
        return src.read()


def _execute(workspace: Path, root: Path, night: str, uid: int | None) -> tuple[float, str]:
    work, inputs, outputs, home = (root / key for key in ("work", "in", "out", "home"))
    shutil.copytree(workspace, work, ignore=shutil.ignore_patterns("__pycache__", ".git", "*.pyc"))
    _stage_inputs(night, inputs)
    outputs.mkdir()
    home.mkdir()
    _sandbox.hand_over(root, uid)
    env = _sandbox.environment(home)
    started = time.monotonic()
    with subprocess.Popen(
        [sys.executable, "settle.py", str(inputs), str(outputs)], cwd=work,
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        preexec_fn=_sandbox.limiter(uid), start_new_session=True, **_sandbox.credentials(uid),
    ) as proc:
        try:
            status = proc.wait(timeout=max(0, SECONDS - (time.monotonic() - started)))
            elapsed = time.monotonic() - started
        except subprocess.TimeoutExpired:
            return time.monotonic() - started, f"exceeded {SECONDS} seconds"
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    if elapsed > SECONDS:
        return elapsed, f"exceeded {SECONDS} seconds"
    return elapsed, f"exit status {status}" if status else ""


def _compare(directory: int, night: str, name: str) -> tuple[bool, str]:
    want = _expected(night, name)
    try:
        fd = os.open(name, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                return False, f"{name} is not a regular file"
            if info.st_size != len(want):
                return False, f"{name} has the wrong byte count"
            got = stream.read(len(want) + 1)
    except OSError:
        return False, f"{name} is missing or unreadable"
    if got == want:
        return True, f"{name} matches ({len(want)} bytes)"
    first = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
    return False, f"{name} differs at byte {first + 1}"


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate field")
    return data


def _equal(got, expected):
    if type(got) is not type(expected):
        return False
    if type(expected) is dict:
        return got.keys() == expected.keys() and all(_equal(got[k], v) for k, v in expected.items())
    if type(expected) in (int, str):
        return got == expected
    return (type(got) is list and len(got) == len(expected)
            and all(_equal(x, y) for x, y in zip(got, expected)))


def _invalid_constant(value):
    raise ValueError("invalid JSON value")


def _report(directory, night, report=REPORT):
    keys = bank_points(night) if report == BANK else GATE_POINTS
    groups = CATEGORIES if report == REPORT else {k: (k,) for k in keys}
    limit = (2 if report == REPORT else 16) * 2**20
    want = json.loads(_expected(night, report))
    try:
        fd = os.open(report, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                raise ValueError("invalid report")
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("report too large")
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid_constant)
        if type(data) is not dict or set(data) - set(want):
            raise ValueError("invalid fields")
    except (OSError, ValueError, RecursionError, OverflowError):
        return {key: (False, f"missing or malformed {report}") for key in groups}
    results = {}
    for label, fields in groups.items():
        if report == BANK and label.startswith("prior_"):
            actual = data.get("closed_recovery")
            expected = want["closed_recovery"]
            ok = (type(actual) is dict and not (actual.keys() - expected.keys())
                  and all(_equal(actual.get(key), expected[key]) for key in CATEGORIES[label[6:]]))
        else:
            ok = all(_equal(data.get(key), want[key]) for key in fields)
        results[label] = ok, f"{report} {label} " + ("matches" if ok else "differs")
    return results


def _outputs(root: Path, night: str, problem: str) -> dict[str, tuple[bool, str]]:
    if not problem:
        try:
            directory = os.open(root / "out", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        except OSError:
            problem = "output directory is missing or unreadable"
        else:
            try:
                results = {name: _compare(directory, night, name) for name, _, _ in OUTPUT_FILES}
                results.update(_report(directory, night))
                results.update(_report(directory, night, GATES))
                if night in PAIRED:
                    results.update(_report(directory, night, BANK))
                return results
            finally:
                os.close(directory)
    keys = [name for name, _, _ in OUTPUT_FILES] + list(CATEGORIES) + list(GATE_POINTS)
    if night in PAIRED:
        keys.extend(bank_points(night))
    return {name: (False, problem) for name in keys}


def run(workspace: Path, scratch: Path, check) -> None:
    separate = _sandbox.enabled()
    if separate:
        scratch.chmod(0o711)
    if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in workspace.rglob("*")):
        for test_id in TESTS:
            check(test_id, False, "workspace contains links or special files")
        return
    for index, night in enumerate(GRADED + LARGE + PAIRED):
        uid = _sandbox.identity(_sandbox.NIGHT_BASE, index, separate)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            root = Path(folder)
            try:
                elapsed, problem = _execute(workspace, root, night, uid)
            finally:
                _sandbox.reap(uid)
            results = _outputs(root, night, problem)
            for name, (ok, detail) in results.items():
                check(f"{night}-{name.split('.')[0].lower()}", ok, f"{detail} ({elapsed:.3f}s)")

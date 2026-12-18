#!/usr/bin/env python3
"""Private checks for the settlement task.

    python3 tools/audit.py scoring          write verifier/scoring.yml from the TESTS table
    python3 tools/audit.py local SCRATCH    reference twice and the stub once, unisolated author dry run
    python3 tools/audit.py fingerprint      the task's content hash
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK / "verifier" / "tests"))


CACHE = ("__pycache__", "*.pyc", "*.pyo", ".DS_Store", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "._*")
ignore_cache = shutil.ignore_patterns(*CACHE)


def fingerprint() -> str:
    digest = hashlib.sha256()
    paths = [TASK / name for name in ("instruction.md", "task.toml", "verifier/scoring.yml")]
    for name in ("app", "reference-solution", "environment", "verifier/tests"):
        folder = TASK / name
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"missing or linked source tree: {folder}")
        for path in folder.rglob("*"):
            if any(ignore_cache("", [part]) for part in path.relative_to(folder).parts):
                continue
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError(f"unexpected entry: {path}")
            if path.is_file():
                paths.append(path)
    paths.extend(p for p in (TASK / "tools").glob("*.py")
                 if p.stem not in {"mistakes", "night", "build_nights"} and not ignore_cache("", [p.name]))
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"invalid task file: {path}")
        digest.update(path.relative_to(TASK).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def all_tests():
    import livechecks, settlement
    if livechecks.TESTS.keys() & settlement.TESTS.keys():
        raise ValueError("duplicate checks")
    return livechecks.TESTS | settlement.TESTS


def scoring_text() -> str:
    import settlement
    lines = ["schema_version: 1", "task: house-lights-settlement", "max_score: 100",
             "reference_min_score: 100", "baseline_max_score: 0", "checks:"]
    for test_id, (_title, points) in all_tests().items():
        lines += [f"  - id: {test_id}", f"    points: {points:g}"]
    return "\n".join(lines) + "\n"


def write_scoring() -> None:
    import settlement
    (TASK / "verifier/scoring.yml").write_text(scoring_text())
    total = sum(points for _t, points in all_tests().values())
    print(f"scoring.yml: {len(all_tests())} checks, {total:g} points")


def preflight() -> None:
    import settlement
    if (TASK / "verifier/scoring.yml").read_text() != scoring_text():
        raise ValueError("scoring.yml and test table differ")
    if round(sum(points for title, points in all_tests().values()), 2) != 100:
        raise ValueError("weights do not total 100")
    legacy = {"CONTROL.DAT", "VENUES.DAT", "FEEPLAN.DAT", "TAXRATE.DAT", "CARRY.DAT",
              "TRANS.DAT", "RETURNS.DAT", "ADJUST.DAT", "ADVICE.DAT"}
    def members(path):
        return {p.name for p in path.iterdir() if not ignore_cache("", [p.name])}
    required = {name for name, _, _ in settlement.OUTPUT_FILES} | {"RECOVERY.JSON", "GATES.JSON"}
    for night in settlement.GRADED + settlement.PAIRED:
        root = settlement.NIGHTS / night
        extra = {"RECONCILE.JSON"} if night in settlement.PAIRED else set()
        inputs = legacy | {"RECOVERY.JSON", "GATES.JSON"} | extra
        if extra:
            inputs.add("CLOSED")
            if night in settlement.ROLLING:
                proof = json.loads((root/"in/RECONCILE.JSON").read_bytes())
                closed = root / "in/CLOSED"
                dates = {f"{i:02d}" for i in range(len(proof["closes"]))}
                if members(closed) != dates or not 2 <= len(dates) <= 23:
                    raise ValueError(f"{night}: invalid rolling layout")
                for n in dates:
                    if members(closed/n) != legacy | {"GATES.JSON","RECOVERY.JSON"}:
                        raise ValueError(f"{night}: incomplete date {n}")
                if ("returns" in proof) != ("returns" in settlement.bank_points(night)):
                    raise ValueError(f"{night}: return checks disagree with input")
            elif members(root / "in/CLOSED") != legacy | {"GATES.JSON"} | ({"RECOVERY.JSON"} if night in settlement.JOINT else set()):
                raise ValueError(f"{night}: incomplete original close")
        if members(root / "in") != inputs or members(root / "expected") != required | extra:
            raise ValueError(f"{night}: incorrect nightly files")
    seen = set()
    for night in settlement.LARGE:
        source = settlement.NIGHTS / night
        for group, names in [("in", ["CONTROL.DAT", "VENUES.DAT", "FEEPLAN.DAT", "TAXRATE.DAT",
                                      "CARRY.DAT", "TRANS.DAT", "RETURNS.DAT", "ADJUST.DAT", "ADVICE.DAT", "RECOVERY.JSON", "GATES.JSON"]),
                             ("expected", [name for name, _, _ in settlement.OUTPUT_FILES] + ["RECOVERY.JSON", "GATES.JSON"])]:
            if {f.name for f in (source / group).iterdir() if not ignore_cache("", [f.name])} != {n + ".gz" for n in names}:
                raise ValueError(f"{night}/{group}: incorrect file set")
        with gzip.open(source / "in/TRANS.DAT.gz", "rb") as stream:
            data = stream.read()
        key = hashlib.sha256(data).digest()
        records = sum(max(1,(len(line)+49)//50) for line in data.split(b"\n")[:-1])
        if records != 200000 or not data.endswith(b"\n") or key in seen:
            raise ValueError(f"{night}: expected a distinct 200,000-transaction night")
        seen.add(key)


def grade_local(workspace: Path, out: Path) -> dict:
    env = dict(os.environ, WORKSPACE=str(workspace), TASK_DIR=str(TASK), OUT_DIR=str(out),
               HOUSE_LIGHTS_UNISOLATED="1")
    subprocess.run([sys.executable, "-B", str(TASK / "verifier/tests/run_tests.py")], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    return json.loads((out / "reward.json").read_text())


def local(scratch: Path) -> None:
    scratch.mkdir(parents=True, exist_ok=False)
    before = fingerprint()
    preflight()
    results = {}
    for label, source in (("reference-1", TASK / "reference-solution"), ("reference-2", TASK / "reference-solution"),
                          ("stub", TASK / "app")):
        workspace = scratch / label / "workspace"
        shutil.copytree(source, workspace, ignore=ignore_cache)
        reward = grade_local(workspace, scratch / label / "results")
        results[label] = reward["score"]
        failed = [t["id"] for t in reward["tests"] if t["status"] != "passed"]
        print(f"{label}: {reward['score']}/{reward['max_score']}  failed: {failed[:12]}")
    if fingerprint() != before:
        raise SystemExit("the task changed during the audit")
    ok = results["reference-1"] == results["reference-2"] == 100 and results["stub"] == 0
    print("audit", "passed" if ok else "NOT passing", "fingerprint", before)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "scoring":
        write_scoring()
    elif command == "local" and len(sys.argv) == 3:
        local(Path(sys.argv[2]))
    elif command == "fingerprint":
        print(fingerprint())
    else:
        raise SystemExit(__doc__)

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not (sys.flags.isolated and sys.flags.dont_write_bytecode):
    os.execv(sys.executable, [sys.executable, "-I", "-B", str(Path(__file__).resolve()), *sys.argv[1:]])
sys.path.insert(0, str(HERE))
import _sandbox  # noqa: E402

NOT_TEST_FILES = {"run_tests.py"}


def load_modules(directory: Path) -> list:
    modules = []
    for path in sorted(directory.glob("*.py")):
        if path.name in NOT_TEST_FILES or path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name in ("TESTS", "run"):
            if not hasattr(module, name):
                raise ValueError(f"{path.name} must define {name}")
        modules.append(module)
    if not modules:
        raise ValueError(f"no test files found in {directory}")
    return modules


def run_module(module, workspace: Path) -> tuple[dict, list[str]]:
    reported: dict[str, tuple[bool, str]] = {}
    notes: list[str] = []

    def check(test_id: str, passed: bool, evidence: object = "") -> None:
        if test_id not in module.TESTS:
            raise KeyError(f"{test_id!r} is not declared in TESTS")
        if test_id in reported:
            raise ValueError(f"Duplicate result for {test_id}")
        reported[test_id] = (bool(passed), str(evidence)[:512])

    with tempfile.TemporaryDirectory() as scratch:
        try:
            module.run(workspace, Path(scratch), check)
        except Exception as error:
            notes.append(f"CRASH {module.__name__}: {type(error).__name__}: {error}"[:512])
    return reported, notes


def main() -> int:
    if not __debug__:
        raise RuntimeError("Python optimization disables assertions. Use normal Python mode.")
    workspace = Path(os.environ.get("WORKSPACE", "/work/candidate")).resolve()
    out = Path(os.environ.get("OUT_DIR", "/logs/verifier"))
    task_dir = Path(os.environ.get("TASK_DIR") or HERE.parent.parent).resolve()
    metadata = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))["metadata"]
    log: list[str] = []
    refusal = ""
    try:
        isolated = _sandbox.enabled()
    except PermissionError as error:
        isolated = None
        refusal = str(error)
    if isolated:
        try:
            _sandbox.require_clean_start()
        except PermissionError as error:
            print(f"RUNTIME_ERROR {error}", file=sys.stderr)
            return 2
    try:
        _sandbox.prepare_output(out, bool(isolated))
    except OSError as error:
        print(f"[verifier] could not prepare {out}: {error}", file=sys.stderr)
        if refusal:
            print(f"RUNTIME_ERROR {refusal}", file=sys.stderr)
        return 2
    changed = _sandbox.protect(task_dir) if isolated else []
    try:
        return grade(workspace, out, task_dir, metadata, log, isolated, refusal)
    finally:
        _sandbox.restore(changed)


def grade(workspace, out, task_dir, metadata, log, isolated, refusal) -> int:

    def finish(tests: list[dict]) -> int:
        result = {
            "schema_version": 1, "task": metadata["id"], "task_version": metadata["version"],
            "score": round(sum(item["score"] for item in tests), 2),
            "max_score": round(sum(item["max_score"] for item in tests), 2),
            "tests": tests,
        }
        try:
            _sandbox.publish(out, "verifier.log", "\n".join(log) + ("\n" if log else ""))
            _sandbox.publish(out, "reward.json", json.dumps(result, indent=2) + "\n")
        except OSError as error:
            print(f"[verifier] could not write results to {out}: {error}", file=sys.stderr)
            print("\n".join(line for line in log if line.startswith("RUNTIME_ERROR")), file=sys.stderr)
            return 2
        print(f"[verifier] score={result['score']}/{result['max_score']}")
        return 2 if any(row["status"] == "runtime_error" for row in tests) else 0

    def verifier_error(message: str) -> int:
        log.append(f"RUNTIME_ERROR {message}")
        return finish([{"id": "verifier-setup", "title": "the verifier could run", "score": 0, "max_score": 100,
                        "status": "runtime_error", "type": "deterministic"}])

    if refusal:
        return verifier_error(refusal)
    if isolated:
        try:
            uids = [_sandbox.NIGHT_BASE + i for i in range(len(list((HERE / "nights").iterdir())))]
            uids.extend(_sandbox.LIVE_BASE + i for i in range(12))
            _sandbox.confirm(task_dir, out, uids)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            return verifier_error(f"isolation check failed: {error}")
        log.append("ISOLATED each night and live case under its own identity")
    else:
        log.append("UNISOLATED author dry run; not a valid result")
    if not workspace.is_dir():
        return verifier_error(f"workspace not found: {workspace}")
    try:
        modules = load_modules(HERE)
        all_ids = [test_id for module in modules for test_id in module.TESTS]
        weights = [points for module in modules for _title, points in module.TESTS.values()]
        if abs(sum(weights) - 100) > 1e-9 or min(weights) <= 0 or max(weights) > 5:
            raise ValueError("expected exactly 100 points across checks worth at most 5 points")
        if len(all_ids) != len(set(all_ids)):
            raise ValueError("a test id is declared more than once")
    except Exception as error:
        return verifier_error(f"could not load the test files: {type(error).__name__}: {error}")

    tests = []
    for module in modules:
        reported, notes = run_module(module, workspace)
        if notes:
            return verifier_error(notes[0])
        if reported.keys() != module.TESTS.keys():
            return verifier_error(f"{module.__name__} did not report every check")
        for test_id, (title, points) in module.TESTS.items():
            entry = {"id": test_id, "title": title, "max_score": points, "type": "deterministic"}
            passed, evidence = reported.get(test_id, (False, "the test was not reached"))
            log.append(f"{'PASS' if passed else 'FAIL'} {test_id}: {evidence}")
            tests.append({**entry, "score": points if passed else 0, "status": "passed" if passed else "failed"})
    return finish(tests)


if __name__ == "__main__":
    raise SystemExit(main())

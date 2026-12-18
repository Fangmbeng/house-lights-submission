#!/usr/bin/env python3
"""Grade a finished workspace offline in the task image, under separate users.

    python3 tools/isolated.py WORKSPACE NEW_RESULTS_DIR [--image house-lights-settlement-verifier:v15]

The verifier and the expected files stay in a root-only folder; the
candidate's settle.py runs under a fresh unprivileged UID per night with no network.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

from audit import TASK, fingerprint, ignore_cache, preflight


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--image", default="house-lights-settlement-verifier:v15")
    args = cli.parse_args()
    src = args.candidate.resolve()
    if not (src / "settle.py").is_file() or args.output.exists():
        cli.error("Use a workspace with settle.py and a new results directory")
    if any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in src.rglob("*")):
        cli.error("The workspace must contain only regular files and directories")
    initial_version = fingerprint()
    preflight()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        private = root / "judge"
        private.mkdir()
        shutil.copyfile(TASK / "task.toml", private / "task.toml")
        shutil.copyfile(TASK / "tools/inside.py", private / "inside.py")
        shutil.copytree(TASK / "verifier" / "tests", private / "verifier" / "tests",
                        ignore=ignore_cache)
        candidate = root / "public/candidate"
        shutil.copytree(src, candidate, ignore=ignore_cache)
        captured = {p.relative_to(candidate).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(candidate.rglob("*")) if p.is_file()}
        cmd = ["docker", "run", "--rm", "--pull=never", "--init", "--network=none", "--read-only", "--cpus=2",
               "--memory=2g", "--pids-limit=512", "--security-opt=no-new-privileges",
               "--cap-drop=ALL", "--cap-add=CHOWN", "--cap-add=DAC_OVERRIDE", "--cap-add=FOWNER",
               "--cap-add=KILL", "--cap-add=SETUID", "--cap-add=SETGID", "--user=0:0",
               "--tmpfs=/tmp:rw,nosuid,nodev,size=768m",
               "-v", str(private) + ":/root/judge:ro", "-v", str(root / "public") + ":/input:ro",
               "-w", "/root/judge", args.image, "python3", "-I", "-B", "inside.py"]
        raw = subprocess.run(cmd, timeout=2760, capture_output=True, text=True)
        if raw.returncode:
            raise SystemExit(raw.stderr[-1500:] or "Grader failed to complete")
        results = json.loads(raw.stdout)
    if fingerprint() != initial_version:
        raise SystemExit("Task changed during grading. Repeat on a frozen version.")
    args.output.mkdir(parents=True, exist_ok=False)
    for key in ("verifier.log", "reward.json"):
        (args.output / key).write_text(results[key])
    meta = tomllib.loads((TASK / "task.toml").read_text())["metadata"]
    score = json.loads(results["reward.json"])["score"]
    record = dict(task=meta["id"], task_version=meta["version"], task_sha256=initial_version,
                  image=args.image, score=score, candidate_sha256=captured)
    (args.output / "task-version.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"Verified offline under separate users. Score {score}/100.")


if __name__ == "__main__":
    main()

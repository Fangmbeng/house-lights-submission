"""Private entry point for the read-only, offline grading container."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    private = Path("/root/judge")
    if Path.cwd() != private or os.geteuid() != 0 or not Path("/.dockerenv").is_file():
        raise SystemExit("Use tools/isolated.py outside the container")
    output = Path("/tmp/reports")
    output.mkdir(mode=0o700)
    source = Path("/input/candidate")
    probe = """import os
assert os.getuid() == 60100
assert not os.access('/root/judge/task.toml', os.R_OK)
assert not os.access('/root/judge/verifier/tests/settlement.py', os.R_OK)
assert not os.access('/tmp/reports', os.W_OK)
assert not os.access('/input/candidate', os.W_OK)
"""
    subprocess.run([sys.executable, "-I", "-c", probe], cwd="/tmp", user=60100, group=60100,
                   extra_groups=[], timeout=30, check=True, env=dict(PATH=os.environ["PATH"]))
    env = dict(PATH=os.environ["PATH"], WORKSPACE=str(source), TASK_DIR=str(private), OUT_DIR=str(output))
    subprocess.run([sys.executable, "verifier/tests/run_tests.py"],
                   env=env, timeout=2700, check=True, stdout=subprocess.DEVNULL)
    print(json.dumps({name: (output / name).read_text() for name in ("verifier.log", "reward.json")}))


if __name__ == "__main__":
    main()

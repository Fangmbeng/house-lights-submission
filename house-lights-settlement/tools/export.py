#!/usr/bin/env python3
"""Copy only the public instruction and complete starter into NEW_FOLDER.

    python3 tools/export.py NEW_FOLDER
"""
import re
import shutil
import sys
from pathlib import Path

from audit import TASK, ignore_cache

PRIVATE = re.compile(
    rb"verifier|hidden|mutant|reference.solution|scoring|graded|grader|benchmark|rlvr|"
    rb"reward|proof.of.work|oracle|evaluation|gnucobol is installed|cobc -x -I \S+/|"
    rb"/Users/|/root/judge|BEGIN (?:OPENSSH |RSA )?PRIVATE KEY", re.I)
PUBLIC = re.compile(
    r"instruction\.md|app/(?:README\.md|config\.toml|settle\.py|legacy/(?:"
    r"SETTLE\.cbl|settle\.sh|copy/\w+\.cpy|runs/(?:\d{8}|p0[1-7]|u0[12])/(?:in/(?:CLOSED/(?:0[01]/)?)?\w+\.(?:DAT|JSON)|out/\w+\.(?:RPT|ACH|DAT|NEW|JSON))))")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    dest = Path(sys.argv[1]).resolve()
    if dest.exists() or dest.is_relative_to(TASK):
        raise SystemExit("use a new folder outside the task")
    files = {}
    for path in [TASK / "instruction.md", TASK / "app", *(TASK / "app").rglob("*")]:
        name = path.relative_to(TASK)
        if any(ignore_cache("", [part]) for part in name.parts):
            continue
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise SystemExit(f"unexpected file type: {name}")
        if path.is_dir():
            continue
        if not PUBLIC.fullmatch(name.as_posix()):
            raise SystemExit(f"unexpected public file: {name}")
        data = path.read_bytes()
        if PRIVATE.search(data) or PRIVATE.search(bytes(name)):
            raise SystemExit(f"private marker in {name}")
        files[name] = data
    if len(files[Path("app/settle.py")]) > 1024:
        raise SystemExit("unexpected starter size")
    dest.mkdir(parents=True)
    for name, data in files.items():
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        shutil.copymode(TASK / name, out)
    print(f"exported {len(files)} files, {sum(map(len, files.values())):,} bytes")
    print("no private markers found")


if __name__ == "__main__":
    main()

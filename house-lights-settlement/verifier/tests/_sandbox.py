"""Separate identities for submitted processes. Imported by the graders, not a test module.

The declared verifier command must run as root on Linux. Each nightly invocation and live
case then runs under its own unprivileged identity, the task package and the captures become
private to the grader, a dirty start is refused and the result files stay root-owned.
Author dry runs on another system, or on Linux with HOUSE_LIGHTS_UNISOLATED=1, are not isolated.
"""
from __future__ import annotations

import json
import os
import resource
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

NIGHT_BASE = 60100
LIVE_BASE = 60300
ADDRESS_SPACE = 1024 ** 3
PROCESS_CAP = 256
UNISOLATED = "HOUSE_LIGHTS_UNISOLATED"
TESTS_DIR = Path(__file__).resolve().parent
UNPROTECTED: list[str] = []


def enabled() -> bool:
    """True when submitted processes get their own identities, False for an author dry run.

    Submissions are graded in the Linux verifier image as root. On Linux any other user is
    refused unless the author override is set, so a misconfigured runner fails closed.
    """
    if not sys.platform.startswith("linux"):
        return False
    if os.geteuid() == 0:
        if os.environ.get(UNISOLATED) == "1" or not Path("/.dockerenv").is_file():
            raise PermissionError("Use the dedicated verifier container. Root host runs are disabled.")
        return True
    if os.environ.get(UNISOLATED) == "1":
        return False
    raise PermissionError("the verifier must run as root on Linux to isolate the submission; "
                          f"{UNISOLATED}=1 permits an unisolated author dry run only")


def identity(base: int, index: int, isolated: bool) -> int | None:
    return base + index if isolated else None


def credentials(uid: int | None) -> dict:
    return {} if uid is None else dict(user=uid, group=uid, extra_groups=[])


def limiter(uid: int | None):
    """Resource limits applied in the child after it has changed identity."""
    def apply() -> None:
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (ADDRESS_SPACE, ADDRESS_SPACE))
            if uid is not None:
                resource.setrlimit(resource.RLIMIT_NPROC, (PROCESS_CAP, PROCESS_CAP))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return apply


def environment(home: Path) -> dict:
    return dict(PATH=os.environ.get("PATH", "/usr/bin:/bin"), LANG="C.UTF-8", PYTHONHASHSEED="0",
                PYTHONDONTWRITEBYTECODE="1", HOME=str(home), TMPDIR=str(home))


def hand_over(root: Path, uid: int | None) -> None:
    """Give one scenario's scratch tree to its identity; the parent stays traversable only."""
    if uid is None:
        return
    root.chmod(0o711)
    for entry in root.rglob("*"):
        os.chown(entry, uid, uid, follow_symlinks=False)


def _processes():
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            fields = dict(line.split(":", 1) for line in (entry / "status").read_text().splitlines()
                          if ":" in line)
        except (OSError, ValueError):
            continue
        state = fields.get("State", "").split()
        if state and state[0] in ("Z", "X"):
            continue
        uids = {int(value) for value in fields.get("Uid", "").split()}
        yield int(entry.name), uids


def survivors(uid: int) -> list[int]:
    return [pid for pid, uids in _processes() if uid in uids]


def reap(uid: int | None) -> None:
    """Stop every process still running under a submitted identity, including detached ones."""
    if uid is None:
        return
    code = "import os, signal\ntry:\n    os.kill(-1, signal.SIGKILL)\nexcept OSError:\n    pass\n"
    for _ in range(100):
        subprocess.run([sys.executable, "-I", "-S", "-c", code], env={}, cwd="/",
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10, check=False, **credentials(uid))
        _collect()
        if not survivors(uid):
            return
        time.sleep(0.02)
    raise RuntimeError(f"processes under identity {uid} could not be stopped")


def _collect() -> None:
    while True:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            return


def require_clean_start() -> None:
    """Accept only a clean verifier instance. Never signal unrelated identities."""
    if any(uids - {0} for _pid, uids in _processes()):
        raise PermissionError("Use a fresh verifier container without existing unprivileged processes.")


def protect(task_dir: Path) -> list[tuple[Path, int]]:
    """Make the task package and the captures traversable by the grader alone."""
    targets = [TESTS_DIR]
    if TESTS_DIR.parent.name == "verifier":
        targets.append(TESTS_DIR.parent)
    if task_dir != Path(task_dir.anchor) and (task_dir / "task.toml").is_file():
        targets.append(task_dir)
    changed = []
    for path in dict.fromkeys(targets):
        try:
            info = os.lstat(path)
            if stat.S_ISDIR(info.st_mode) and info.st_mode & 0o077:
                os.chmod(path, stat.S_IMODE(info.st_mode) & 0o700)
                changed.append((path, stat.S_IMODE(info.st_mode)))
        except OSError as error:
            UNPROTECTED.append(f"{path} ({error.strerror})")
    return changed


def restore(changed: list[tuple[Path, int]]) -> None:
    for path, mode in reversed(changed):
        try:
            os.chmod(path, mode)
        except OSError:
            pass


PROBE = """import json, os, sys
paths = json.loads(sys.argv[1])
found = [p for p in paths["read"] if os.path.lexists(p) and os.access(p, os.R_OK)]
found += [p for p in paths["search"] if os.path.lexists(p) and os.access(p, os.X_OK)]
found += [p for p in paths["write"] if os.path.lexists(p) and os.access(p, os.W_OK)]
print(json.dumps(found))
"""


def confirm(task_dir: Path, out: Path, uids: list[int]) -> None:
    """Refuse to grade if a submitted identity could read the captures or change the results."""
    sample = sorted((TESTS_DIR / "nights").glob("*/expected/*"))[:1]
    read = [TESTS_DIR / "settlement.py", TESTS_DIR / "nights", *sample]
    search = [TESTS_DIR, TESTS_DIR / "nights"]
    for name in ("reference-solution", "verifier/mutants", "reference-runs"):
        if (task_dir / name).exists():
            read.append(task_dir / name)
            search.append(task_dir / name)
    write = [out, out / "reward.json", out / "verifier.log", TESTS_DIR]
    paths = json.dumps({key: [str(p) for p in value]
                        for key, value in (("read", read), ("search", search), ("write", write))})
    owners = {os.lstat(p).st_uid for p in read + search + write if os.path.lexists(p)}
    if owners & set(uids):
        raise PermissionError("a submitted identity owns part of the private task")
    for uid in uids:
        result = subprocess.run([sys.executable, "-I", "-S", "-c", PROBE, paths], env={}, cwd="/",
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
                                check=True, **credentials(uid))
        exposed = json.loads(result.stdout)
        if exposed:
            advice = ""
            if UNPROTECTED:
                advice = ("; could not restrict " + ", ".join(UNPROTECTED[:3]) + ": copy the task package to a "
                          "writable path or place it below a directory only root can enter")
            raise PermissionError("submitted code could reach " + ", ".join(exposed[:4]) + advice)


def prepare_output(out: Path, isolated: bool) -> None:
    out.mkdir(parents=True, exist_ok=True)
    if isolated:
        os.chown(out, 0, 0)
        os.chmod(out, 0o755)
    for name in ("reward.json", "verifier.log"):
        _clear(out / name)


def _clear(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()


def publish(out: Path, name: str, text: str) -> None:
    """Write one result file atomically so no partial or redirected copy is visible."""
    _clear(out / name)
    temporary = out / f".{name}.partial"
    _clear(temporary)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)
    os.replace(temporary, out / name)

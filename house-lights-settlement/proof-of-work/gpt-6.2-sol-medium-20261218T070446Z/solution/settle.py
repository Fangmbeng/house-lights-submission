import json
from pathlib import Path
import sys

from finance import Night
from gates import Desk, compact, live
from recovery import Journal, ordinary


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def desk_for(directory):
    desk = Desk()
    desk.deliver(read_json(directory / "GATES.JSON")["batches"])
    return desk


def main(argv):
    if len(argv) != 3:
        print("usage: settle.py INPUT_DIR OUTPUT_DIR", file=sys.stderr)
        return 2
    if argv[1] == "gates":
        sys.stdout.write(compact(live(Path(argv[2]), json.load(sys.stdin))))
        return 0
    directory, output = map(Path, argv[1:])
    night = Night(directory)
    desk = desk_for(directory)
    journal = Journal(read_json(directory / "RECOVERY.JSON"))
    if (directory / "RECONCILE.JSON").exists():
        from reconciliation import reconcile
        settlement, recovery, reconciliation = reconcile(
            directory, night, desk, journal, read_json(directory / "RECONCILE.JSON"))
        (output / "RECONCILE.JSON").write_text(compact(reconciliation), encoding="utf-8")
    else:
        history, recovery = ordinary(journal)
        settlement = night.settle(journal.rows(history), desk, report=True)
    settlement.write(output)
    (output / "RECOVERY.JSON").write_text(compact(recovery), encoding="utf-8")
    (output / "GATES.JSON").write_text(compact(desk.snapshot()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

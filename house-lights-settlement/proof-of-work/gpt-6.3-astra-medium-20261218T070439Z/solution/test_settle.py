"""Offline integration tests for the two settlement commands."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parent
COMMAND = [sys.executable, str(ROOT / 'settle.py')]


class SettlementTests(unittest.TestCase):
    def test_production_runs(self):
        for run in sorted((ROOT / 'legacy' / 'runs').iterdir()):
            with self.subTest(run=run.name), TemporaryDirectory() as directory:
                subprocess.run([*COMMAND, run / 'in', directory], check=True, timeout=30)
                expected = run / 'out'
                actual = Path(directory)
                self.assertEqual({f.name for f in actual.iterdir()},
                                 {f.name for f in expected.iterdir()})
                for file in expected.iterdir():
                    output = actual / file.name
                    if file.suffix == '.JSON':
                        self.assertEqual(json.loads(output.read_bytes()),
                                         json.loads(file.read_bytes()), file.name)
                    else:
                        self.assertEqual(output.read_bytes(), file.read_bytes(), file.name)

    def test_live_races(self):
        with TemporaryDirectory() as directory:
            def send(message):
                response = subprocess.check_output(
                    [*COMMAND, 'gates', directory], input=json.dumps(message).encode(), timeout=5)
                return json.loads(response)

            ticket = 'VISITOR01'
            edges = [('ENTRY', 'A'), ('ENTRY', 'B'), ('A', 'GATE'), ('B', 'GATE')]
            first = dict(base=0, key='OPEN', scans=[[ticket, 60, 'V0001', 1000]],
                         edits=[[ticket, a, b, 0, 1440, 1] for a, b in edges])
            pair = [['A'], ['B']]
            receipt = dict(version=1, admissions=[[ticket, pair]], changes=[])
            corrections = [dict(base=1, key=a, edits=[[ticket, a, 'GATE', 60, 61, 0]],
                                scans=[]) for a in ('A', 'B')]
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(list(pool.map(send, [first, first])), [receipt, receipt])
                results = list(pool.map(send, corrections))
            second = dict(version=2, admissions=[], changes=[[ticket, pair, []]])
            self.assertCountEqual(results, [second, dict(error='stale', version=2)])
            self.assertEqual(send(first), receipt)
            self.assertEqual(send(dict(first, base=2)), dict(error='conflict', version=2))
            self.assertEqual(send(dict(first, base=2, key='REPEAT')),
                             dict(error='duplicate', version=2))
            self.assertEqual(send({'read': True}), dict(
                receipts=[receipt, second], original=[[ticket, pair]], current=[[ticket, []]],
                publications=[[2, ticket, pair, []]], refunds=[[ticket, 'V0001', 1000]]))


if __name__ == '__main__':
    unittest.main()

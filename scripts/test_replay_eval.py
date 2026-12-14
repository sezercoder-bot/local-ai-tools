from pathlib import Path
import unittest
from replay_eval import compare, load_cases, read_run


class Replay(unittest.TestCase):
    def test_shifts(self):
        cases = load_cases(Path("examples/eval.jsonl"))
        r = compare(cases, {"addition":"4","definition":"x"},
                    {"addition":"7","definition":"key value"})
        self.assertEqual(r["regressed"], ["addition"])
        self.assertEqual(r["improved"], ["definition"])
        self.assertEqual(compare(cases, {}, {})["missing_after"], ["addition","definition"])

    def test_unknown(self):
        with self.assertRaises(ValueError):
            read_run(Path("examples/baseline.jsonl"), {"other"})

"""Score saved answers and compare two runs without contacting a model."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_checks import load_cases


def read_run(path, valid):
    answers = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        key = row.get("id") if isinstance(row, dict) else None
        if (not isinstance(key, str) or key not in valid or key in answers
                or not isinstance(row.get("answer"), str)):
            raise ValueError(f"Invalid, unknown or repeated answer on line {number}")
        answers[key] = row["answer"]
    return answers


def compare(cases, before, after):
    report = {"total": len(cases), "before": 0, "after": 0, "improved": [],
              "regressed": [], "missing_before": [], "missing_after": [], "still_wrong": []}
    for case in cases:
        key = case.label
        for name, run in (("before", before), ("after", after)):
            if key not in run:
                report["missing_" + name].append(key)
        old = key in before and case.matches(before[key])
        new = key in after and case.matches(after[key])
        report["before"] += old
        report["after"] += new
        if key in before and key in after:
            if old != new:
                report["improved" if new else "regressed"].append(key)
            elif not new:
                report["still_wrong"].append(key)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cases", "before", "after"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        cases = load_cases(args.cases)
        valid = {c.label for c in cases}
        result = compare(cases, read_run(args.before, valid), read_run(args.after, valid))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    sys.exit(3 if result["regressed"] or result["missing_before"] or result["missing_after"] else 0)

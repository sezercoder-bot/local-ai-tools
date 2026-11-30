"""Validate CSV data and load local model evaluation cases."""

import csv
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class CheckReport:
    markdown: str
    passed: bool


@dataclass(frozen=True)
class EvalCase:
    label: str
    prompt: str
    expected: str
    match: str

    def matches(self, answer: str) -> bool:
        if self.match == "contains":
            return self.expected in answer
        return self.expected == answer.strip()


def load_cases(path: Path) -> list[EvalCase]:
    cases = []
    labels = set()
    for line, source in enumerate(path.read_text(encoding="utf-8-sig").split("\n"), 1):
        if not source.strip():
            continue
        try:
            entry = json.loads(source)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON on line {line}: {error.msg}") from error
        if not isinstance(entry, dict) or any(
            not isinstance(entry.get(key), str) or not entry[key].strip()
            for key in ("id", "prompt", "expected")
        ):
            raise ValueError(f"Line {line} requires non-empty id, prompt, and expected strings.")
        label = entry["id"].strip()
        mode = entry.get("match", "exact")
        if label in labels or mode not in ("exact", "contains"):
            raise ValueError(f"Line {line} has a duplicate id or an unsupported match mode.")
        labels.add(label)
        cases.append(EvalCase(label, entry["prompt"], entry["expected"].strip(), mode))
    if not cases:
        raise ValueError("The evaluation file contains no cases.")
    return cases


def calendar_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def inspect_csv(
    path: Path,
    delimiter: str,
    required: list[str],
    key: list[str],
    dates: list[str],
) -> tuple[int, list[tuple[int, str]]]:
    if len(delimiter) != 1 or delimiter in ('"', "\r", "\n", "\0"):
        raise ValueError("The delimiter must be a single character other than a quote or newline.")
    findings = []
    records = 0
    first_seen = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, delimiter=delimiter, strict=True)
        try:
            names = [name.strip() for name in next(reader, [])]
            if not names or any(not name for name in names) or len(names) != len(set(names)):
                raise ValueError("CSV header must contain non-empty, unique column names.")
            positions = {name: index for index, name in enumerate(names)}
            missing = sorted(set(required + key + dates) - positions.keys())
            if missing:
                raise ValueError(f"Unknown CSV columns: {', '.join(missing)}")
            while True:
                line = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                if not row:
                    continue
                records += 1
                if len(row) != len(names):
                    findings.append((line, f"Expected {len(names)} columns, found {len(row)}."))
                    continue
                values = dict(zip(names, (value.strip() for value in row)))
                for name in dict.fromkeys(required + key):
                    if not values[name]:
                        findings.append((line, f"Blank required column: {name}"))
                for name in dict.fromkeys(dates):
                    if values[name] and not calendar_date(values[name]):
                        findings.append((line, f"Invalid YYYY-MM-DD date in column: {name}"))
                if key:
                    identity = tuple(values[name] for name in key)
                    if all(identity):
                        first_line = first_seen.setdefault(identity, line)
                        if first_line != line:
                            findings.append((line, f"Duplicate key. First seen on line {first_line}."))
        except csv.Error as error:
            raise ValueError(f"Malformed CSV near line {reader.line_num}: {error}") from error
    return records, findings

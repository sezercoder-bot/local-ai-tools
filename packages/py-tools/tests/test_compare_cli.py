"""Regression checks for the root CLI's comparison reports."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from local_ai_tools import Generation, Ollama, main


def test_repeated_comparison_excludes_warmup_and_counts_visible_runs(monkeypatch, capsys):
    calls = []
    samples = iter([
        Generation("warmup", 20, 20),
        Generation("one", 1, 3),
        Generation("", None, 6),
        Generation("three", 3, 4),
        Generation("warmup", 20, 20),
        Generation("", None, 4),
        Generation("", None, 2),
        Generation("", None, 3),
    ])

    def fake_generate(self, model, prompt, max_tokens):
        calls.append(model)
        return next(samples)

    monkeypatch.setattr(Ollama, "generate", fake_generate)
    assert main(["compare", "A", "B", "--prompt", "test", "--repeat", "3", "--warmup"]) == 0
    report = capsys.readouterr().out
    assert calls == ["A"] * 4 + ["B"] * 4
    assert "warmup" not in report
    assert "**A median** | 2.000 s (2/3) | 4.000 s" in report
    assert "**B median** | — (0/3) | 3.000 s" in report


def test_default_uses_original_report(monkeypatch, capsys):
    def fake_generate(self, model, prompt, max_tokens):
        return Generation("answer", 0.1, 1)

    monkeypatch.setattr(Ollama, "generate", fake_generate)
    assert main(["compare", "A", "B", "--prompt", "test"]) == 0
    report = capsys.readouterr().out
    assert "| A | 0.100 s | 1.000 s |" in report
    assert "median" not in report
    assert report.count("answer") == 2


@pytest.mark.parametrize("count", ["0", "21"])
def test_repeat_bounds(count):
    with pytest.raises(SystemExit) as error:
        main(["compare", "A", "B", "--prompt", "test", "--repeat", count])
    assert error.value.code == 2

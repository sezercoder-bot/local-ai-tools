"""Small command-line tools for local generation and document search."""

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from local_checks import CheckReport, inspect_csv, load_cases
from local_search import lexical_rank, read_passages, semantic_rank, sentence_embeddings


class BackendError(Exception):
    """A request failed or returned an unexpected response."""


@dataclass(frozen=True)
class Generation:
    text: str
    first_text: float | None
    elapsed: float


class JsonServer:
    def __init__(self, host: str, timeout: float, name: str):
        self.host = host.rstrip("/")
        self.timeout = timeout
        self.name = name

    def request(self, endpoint: str, payload: dict | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        request = Request(f"{self.host}{endpoint}", data=data, headers=headers)
        try:
            return urlopen(request, timeout=self.timeout)
        except HTTPError as error:
            with error:
                body = error.read(4096).decode("utf-8", errors="replace").strip()
            raise BackendError(f"{self.name} returned HTTP {error.code}: {body or error.reason}") from error
        except URLError as error:
            raise BackendError(f"Could not reach {self.name} at {self.host}: {error.reason}") from error

    def json(self, endpoint: str, payload: dict | None = None) -> dict:
        with self.request(endpoint, payload) as response:
            return read_object(response.read(), self.name)


class Ollama(JsonServer):
    def __init__(self, host: str, timeout: float):
        super().__init__(host, timeout, "Ollama")

    def models(self) -> list[dict]:
        models = self.json("/api/tags").get("models")
        if not isinstance(models, list) or any(
            not isinstance(model, dict) or not isinstance(model.get("name"), str)
            for model in models
        ):
            raise BackendError("Ollama returned an invalid model list.")
        return sorted(models, key=lambda model: model["name"].casefold())

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        vectors = self.json("/api/embed", {"model": model, "input": texts}).get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise BackendError("Ollama returned an unexpected number of embeddings.")
        return vectors

    def generate(self, model: str, prompt: str, max_tokens: int) -> Generation:
        payload = {"model": model, "prompt": prompt, "stream": True, "options": {"num_predict": max_tokens}}
        chunks = []
        first_text = None
        started = perf_counter()
        with self.request("/api/generate", payload) as response:
            for line in response:
                if not line.strip():
                    continue
                event = read_object(line, self.name)
                chunk = event.get("response", "")
                if not isinstance(chunk, str):
                    raise BackendError("Ollama returned an invalid response fragment.")
                if first_text is None and chunk.strip():
                    first_text = perf_counter() - started
                chunks.append(chunk)
                if event.get("done") is True:
                    return Generation("".join(chunks), first_text, perf_counter() - started)
        raise BackendError(f"The response from {model} ended before Ollama reported completion.")


def read_object(raw: bytes, name: str) -> dict:
    try:
        value = json.loads(raw)
    except ValueError as error:
        raise BackendError(f"{name} returned invalid JSON.") from error
    if not isinstance(value, dict):
        raise BackendError(f"{name} returned a JSON value instead of an object.")
    if value.get("error"):
        raise BackendError(f"{name}: {value['error']}")
    return value


def fenced(text: str) -> str:
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f} s"


def compare(ollama: Ollama, args: argparse.Namespace) -> str:
    sections = ["# Model comparison", f"## Prompt\n\n{fenced(args.prompt)}"]
    if args.repeat > 1 or args.warmup:
        sections.append(
            f"Measured runs per model: {args.repeat} · Warm-up runs per model: {int(args.warmup)}"
            f" · Token limit: {args.max_tokens}"
        )
    table = ["| Model | First visible text | Total time |", "| --- | ---: | ---: |"]
    answers = []
    for model in args.models:
        if args.warmup:
            ollama.generate(model, args.prompt, args.max_tokens)
        runs = [ollama.generate(model, args.prompt, args.max_tokens) for _ in range(args.repeat)]
        for index, result in enumerate(runs, start=1):
            label = model if args.repeat == 1 else f"{model} · {index}"
            table.append(f"| {cell(label)} | {seconds(result.first_text)} | {seconds(result.elapsed)} |")
            answers.append(f"## {label}\n\n{fenced(result.text or '[No visible text]')}")
        if args.repeat > 1:
            visible = [run.first_text for run in runs if run.first_text is not None]
            first = median(visible) if visible else None
            elapsed = median(run.elapsed for run in runs)
            table.append(
                f"| **{cell(model)} median** | {seconds(first)} ({len(visible)}/{len(runs)}) "
                f"| {seconds(elapsed)} |"
            )
    sections.append("\n".join(table))
    sections.extend(answers)
    return "\n\n".join(sections)


def run_prompts(ollama: Ollama, args: argparse.Namespace) -> str:
    prompts = [line.strip() for line in args.file.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not prompts:
        raise ValueError("The prompt file has no non-empty lines.")
    sections = ["# Prompt runs", f"Model: {args.model}"]
    for index, prompt in enumerate(prompts, 1):
        result = ollama.generate(args.model, prompt, args.max_tokens)
        sections.append(f"## {index}. Prompt\n\n{fenced(prompt)}\n\n{fenced(result.text or '[No visible text]')}")
    return "\n\n".join(sections)


def inventory(ollama: Ollama, _args: argparse.Namespace) -> str:
    models = ollama.models()
    if not models:
        return "# Installed Ollama models\n\nNo models are installed."
    lines = ["# Installed Ollama models", "", "| Model | Size | Quantization |", "| --- | ---: | --- |"]
    for model in models:
        size = model.get("size")
        size_label = f"{size / 1_000_000_000:.2f} GB" if type(size) is int and size >= 0 else "—"
        details = model.get("details")
        quantization = details.get("quantization_level") if isinstance(details, dict) else None
        lines.append(f"| {cell(model['name'])} | {size_label} | {cell(str(quantization or '—'))} |")
    return "\n".join(lines)


def ask(ollama: Ollama, args: argparse.Namespace) -> str:
    if args.backend == "ollama":
        text = ollama.generate(args.model, args.prompt, args.max_tokens).text
    else:
        server = JsonServer(args.host or "http://127.0.0.1:8080", args.timeout, "llama.cpp")
        data = server.json("/v1/chat/completions", {
            "model": args.model,
            "messages": [{"role": "user", "content": args.prompt}],
            "max_tokens": args.max_tokens,
            "stream": False,
        })
        try:
            text = data["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise BackendError("llama.cpp returned an invalid chat response.") from error
        if text is not None and not isinstance(text, str):
            raise BackendError("llama.cpp returned an invalid message body.")
    return f"# Answer\n\nBackend: {args.backend}\n\n{fenced(text or '[No visible text]')}"


def search(ollama: Ollama, args: argparse.Namespace) -> str:
    passages = read_passages(args.path)
    if args.backend == "lexical":
        ranked = lexical_rank(args.query, passages)
    else:
        if args.backend == "sentence-transformers":
            embed = sentence_embeddings(args.model)
        else:
            embed = partial(ollama.embed, args.model)
        prefix_query = "search_query: " if args.nomic_prefixes else ""
        prefix_passage = "search_document: " if args.nomic_prefixes else ""
        ranked = semantic_rank(args.query, passages, embed, prefix_query, prefix_passage)
    output = ["# Local search", f"Backend: {args.backend}", fenced(args.query)]
    if not ranked:
        output.append("No matching passages.")
    for score, hit in ranked[:args.limit]:
        output.extend([f"{hit.path} · lines {hit.start}–{hit.end} · score {score:.3f}", fenced(hit.text)])
    return "\n\n".join(output)


def check_csv(_ollama: Ollama, args: argparse.Namespace) -> CheckReport:
    records, findings = inspect_csv(args.file, args.delimiter, args.required, args.key, args.date)
    report = ["# CSV check", f"Records checked: {records}", f"Findings: {len(findings)}"]
    if findings:
        rows = ["| Source line | Finding |", "| ---: | --- |"]
        rows.extend(f"| {line} | {cell(issue)} |" for line, issue in findings)
        report.append("\n".join(rows))
    return CheckReport("\n\n".join(report), not findings)


def evaluate(ollama: Ollama, args: argparse.Namespace) -> CheckReport:
    cases = load_cases(args.file)
    passed = 0
    details = []
    for case in cases:
        answer = ollama.generate(args.model, case.prompt, args.max_tokens).text
        matched = case.matches(answer)
        passed += matched
        status = "PASS" if matched else "FAIL"
        details.extend([
            f"## {status} · {cell(case.label)}",
            f"Expected ({case.match})\n\n{fenced(case.expected)}",
            f"Observed\n\n{fenced(answer or '[No visible text]')}",
        ])
    report = ["# Prompt evaluation", f"Model: {args.model}", f"Passed: {passed}/{len(cases)}", *details]
    return CheckReport("\n\n".join(report), passed == len(cases))


@dataclass(frozen=True)
class PipelineOutput:
    json_text: str
    exit_code: int


def _import_py_tools():
    py_tools_dir = str(Path(__file__).resolve().parent / "packages" / "py-tools")
    if py_tools_dir not in sys.path:
        sys.path.insert(0, py_tools_dir)
    from core.pipeline import PipelineValidationError, load_pipeline_spec, run_pipeline
    from core.tools import build_default_registry
    return PipelineValidationError, load_pipeline_spec, run_pipeline, build_default_registry


def run_pipeline_cmd(_ollama: Ollama, args: argparse.Namespace) -> PipelineOutput:
    PipelineValidationError, load_pipeline_spec, run_pipeline, build_default_registry = _import_py_tools()
    registry = build_default_registry(root_dir=args.root, memory_db=args.memory_db, profile=args.profile)
    vars_override: dict | None = None
    if args.vars is not None:
        vars_override = json.loads(args.vars)
    try:
        if str(args.spec) == "-":
            raw = sys.stdin.read()
            try:
                spec = json.loads(raw)
            except ValueError as error:
                raise PipelineValidationError(f"Invalid pipeline JSON from stdin: {error}") from error
        else:
            spec = load_pipeline_spec(args.spec)
        trace = run_pipeline(
            spec,
            registry,
            dry_run=args.dry_run,
            vars_override=vars_override,
            continue_on_error=args.continue_on_error,
        )
    except PipelineValidationError as error:
        return PipelineOutput(json.dumps(error.to_dict(), ensure_ascii=False, indent=2), exit_code=2)
    return PipelineOutput(
        json.dumps(trace, ensure_ascii=False, indent=2, default=str),
        exit_code=0 if trace.get("ok") else 1,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="override the selected backend's server URL")
    parser.add_argument("--timeout", type=float, default=120, help="socket timeout in seconds (default: 120)")
    commands = parser.add_subparsers(required=True)
    comparison = commands.add_parser("compare", help="send one prompt to two models")
    comparison.add_argument("models", nargs=2, metavar="MODEL")
    comparison.add_argument("--prompt", required=True)
    comparison.add_argument("--repeat", type=int, default=1, help="measured runs per model (1–20)")
    comparison.add_argument("--warmup", action="store_true", help="discard one initial run per model")
    comparison.set_defaults(handler=compare)
    batch = commands.add_parser("run", help="send each non-empty line in a file to one model")
    batch.add_argument("model")
    batch.add_argument("file", type=Path)
    batch.set_defaults(handler=run_prompts)
    listing = commands.add_parser("inventory", help="list installed models as Markdown")
    listing.set_defaults(handler=inventory)
    question = commands.add_parser("ask", help="send one prompt to Ollama or llama.cpp")
    question.add_argument("model")
    question.add_argument("--prompt", required=True)
    question.add_argument("--backend", choices=("ollama", "llama.cpp"), default="ollama")
    question.set_defaults(handler=ask)
    finder = commands.add_parser("search", help="find matching passages in local Markdown or text files")
    finder.add_argument("path", type=Path)
    finder.add_argument("--query", required=True)
    finder.add_argument("--backend", choices=("lexical", "ollama", "sentence-transformers"), default="lexical")
    finder.add_argument("--model", help="embedding model tag or cached model path")
    finder.add_argument("--nomic-prefixes", action="store_true", help="use Nomic search task prefixes")
    finder.add_argument("--limit", type=int, default=5)
    finder.set_defaults(handler=search)
    csv_check = commands.add_parser("csv-check", help="check CSV structure, fields, keys, and dates")
    csv_check.add_argument("file", type=Path)
    csv_check.add_argument("--delimiter", default=",")
    csv_check.add_argument("--required", action="append", default=[], metavar="COLUMN")
    csv_check.add_argument("--key", action="append", default=[], metavar="COLUMN")
    csv_check.add_argument("--date", action="append", default=[], metavar="COLUMN")
    csv_check.set_defaults(handler=check_csv)
    evaluation = commands.add_parser("eval", help="check model answers against a JSON Lines case file")
    evaluation.add_argument("model")
    evaluation.add_argument("file", type=Path)
    evaluation.set_defaults(handler=evaluate)
    pipe = commands.add_parser("pipeline", help="validate or run a declarative JSON tool pipeline (DAG)")
    pipe.add_argument("spec", type=Path, help="path to JSON pipeline file (or '-' to read from stdin)")
    pipe.add_argument("--root", type=Path, default=Path("."), help="workspace root directory (default: '.')")
    pipe.add_argument("--memory-db", type=Path, default=None, help="SQLite file path for local memory")
    pipe.add_argument(
        "--profile",
        choices=("all", "minimal", "coding", "data", "remote"),
        default="all",
        help="tool profile available to pipeline steps (default: all)",
    )
    pipe.add_argument("--dry-run", action="store_true", help="validate schema/DAG and print execution plan without running tools")
    pipe.add_argument("--vars", default=None, help="JSON object of variable overrides for {{vars.*}}")
    pipe.add_argument("--continue-on-error", action="store_true", help="continue after step failures when possible")
    pipe.set_defaults(handler=run_pipeline_cmd)
    for command in (comparison, batch, listing, question, finder, csv_check, evaluation, pipe):
        command.add_argument("--output", type=Path, help="save output to a file")
    for command in (comparison, batch, question, evaluation):
        command.add_argument("--max-tokens", type=int, default=256, help="generation limit (default: 256)")
    args = parser.parse_args(argv)
    try:
        if args.host is not None:
            host = urlsplit(args.host)
            if host.scheme not in ("http", "https") or not host.hostname or host.query or host.fragment:
                parser.error("--host must be an HTTP(S) server URL without a query or fragment")
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            parser.error("--timeout must be a positive finite number")
        if hasattr(args, "max_tokens") and args.max_tokens < 1:
            parser.error("--max-tokens must be positive")
        if hasattr(args, "prompt") and not args.prompt.strip():
            parser.error("--prompt must contain visible text")
        if args.handler is compare and not 1 <= args.repeat <= 20:
            parser.error("--repeat must be between 1 and 20")
        if args.handler is search:
            if not args.query.strip() or args.limit < 1:
                parser.error("--query must contain text and --limit must be positive")
            if args.backend != "lexical" and not args.model:
                parser.error("--model is required for embedding backends")
            if args.backend == "lexical" and (args.model or args.nomic_prefixes):
                parser.error("--model and --nomic-prefixes require an embedding backend")
        if args.handler is run_pipeline_cmd:
            if not args.root.exists() or not args.root.is_dir():
                parser.error(f"--root must be an existing directory: {args.root}")
            if args.vars is not None:
                try:
                    loaded_vars = json.loads(args.vars)
                except ValueError as error:
                    parser.error(f"--vars must be valid JSON: {error}")
                if not isinstance(loaded_vars, dict):
                    parser.error("--vars must be a JSON object")
            if args.output and str(args.spec) != "-":
                same_path = args.output.resolve() == args.spec.resolve()
                if same_path or (args.output.exists() and args.spec.exists() and args.output.samefile(args.spec)):
                    parser.error("--output must differ from the input file")
        if args.handler in (check_csv, evaluate) and args.output:
            same_path = args.output.resolve() == args.file.resolve()
            if same_path or (args.output.exists() and args.file.exists() and args.output.samefile(args.file)):
                parser.error("--output must differ from the input file")
        ollama = Ollama(args.host or "http://127.0.0.1:11434", args.timeout)
        result = args.handler(ollama, args)
        if isinstance(result, PipelineOutput):
            text = result.json_text + "\n"
            if args.output:
                args.output.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
            return result.exit_code
        markdown = (result.markdown if isinstance(result, CheckReport) else result) + "\n"
        if args.output:
            args.output.write_text(markdown, encoding="utf-8")
        else:
            sys.stdout.write(markdown)
    except (BackendError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 3 if isinstance(result, CheckReport) and not result.passed else 0


if __name__ == "__main__":
    raise SystemExit(main())

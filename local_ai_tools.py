"""Small command-line tools for an Ollama server."""

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class OllamaError(Exception):
    """A request failed or returned an unexpected response."""


@dataclass(frozen=True)
class Generation:
    text: str
    first_text: float | None
    elapsed: float


class Ollama:
    def __init__(self, host: str, timeout: float):
        self.host = host.rstrip("/")
        self.timeout = timeout

    def request(self, endpoint: str, payload: dict | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        request = Request(f"{self.host}{endpoint}", data=data, headers=headers)
        try:
            return urlopen(request, timeout=self.timeout)
        except HTTPError as error:
            with error:
                body = error.read(4096).decode("utf-8", errors="replace").strip()
            raise OllamaError(f"Ollama returned HTTP {error.code}: {body or error.reason}") from error
        except URLError as error:
            raise OllamaError(f"Could not reach Ollama at {self.host}: {error.reason}") from error

    def models(self) -> list[dict]:
        with self.request("/api/tags") as response:
            models = read_object(response.read()).get("models")
        if not isinstance(models, list) or any(
            not isinstance(model, dict) or not isinstance(model.get("name"), str)
            for model in models
        ):
            raise OllamaError("Ollama returned an invalid model list.")
        return sorted(models, key=lambda model: model["name"].casefold())

    def generate(self, model: str, prompt: str, max_tokens: int) -> Generation:
        payload = {"model": model, "prompt": prompt, "stream": True, "options": {"num_predict": max_tokens}}
        chunks = []
        first_text = None
        started = perf_counter()
        with self.request("/api/generate", payload) as response:
            for line in response:
                if not line.strip():
                    continue
                event = read_object(line)
                chunk = event.get("response", "")
                if not isinstance(chunk, str):
                    raise OllamaError("Ollama returned an invalid response fragment.")
                if first_text is None and chunk.strip():
                    first_text = perf_counter() - started
                chunks.append(chunk)
                if event.get("done") is True:
                    return Generation("".join(chunks), first_text, perf_counter() - started)
        raise OllamaError(f"The response from {model} ended before Ollama reported completion.")


def read_object(raw: bytes) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError) as error:
        raise OllamaError("Ollama returned invalid JSON.") from error
    if not isinstance(value, dict):
        raise OllamaError("Ollama returned a JSON value instead of an object.")
    if value.get("error"):
        raise OllamaError(str(value["error"]))
    return value


def fenced(text: str) -> str:
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f} s"


def compare(ollama: Ollama, args: argparse.Namespace) -> str:
    results = [(model, ollama.generate(model, args.prompt, args.max_tokens)) for model in args.models]
    sections = ["# Model comparison", f"## Prompt\n\n{fenced(args.prompt)}"]
    table = ["| Model | First visible text | Total time |", "| --- | ---: | ---: |"]
    for model, result in results:
        table.append(f"| {cell(model)} | {seconds(result.first_text)} | {seconds(result.elapsed)} |")
    sections.append("\n".join(table))
    for model, result in results:
        sections.append(f"## {model}\n\n{fenced(result.text or '[No visible text]')}")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="http://127.0.0.1:11434", help="Ollama server URL")
    parser.add_argument("--timeout", type=float, default=120, help="socket timeout in seconds (default: 120)")
    commands = parser.add_subparsers(required=True)
    comparison = commands.add_parser("compare", help="send one prompt to two models")
    comparison.add_argument("models", nargs=2, metavar="MODEL")
    comparison.add_argument("--prompt", required=True)
    comparison.set_defaults(handler=compare)
    batch = commands.add_parser("run", help="send each non-empty line in a file to one model")
    batch.add_argument("model")
    batch.add_argument("file", type=Path)
    batch.set_defaults(handler=run_prompts)
    listing = commands.add_parser("inventory", help="list installed models as Markdown")
    listing.set_defaults(handler=inventory)
    for command in (comparison, batch, listing):
        command.add_argument("--output", type=Path, help="save Markdown to a file")
    for command in (comparison, batch):
        command.add_argument("--max-tokens", type=int, default=256, help="generation limit (default: 256)")
    args = parser.parse_args(argv)
    try:
        host = urlsplit(args.host)
        if host.scheme not in ("http", "https") or not host.hostname or host.query or host.fragment:
            parser.error("--host must be an HTTP(S) server URL without a query or fragment")
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            parser.error("--timeout must be a positive finite number")
        if hasattr(args, "max_tokens") and args.max_tokens < 1:
            parser.error("--max-tokens must be positive")
        if args.handler is compare and not args.prompt.strip():
            parser.error("--prompt must contain visible text")
        markdown = args.handler(Ollama(args.host, args.timeout), args) + "\n"
        if args.output:
            args.output.write_text(markdown, encoding="utf-8")
        else:
            sys.stdout.write(markdown)
    except (OllamaError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

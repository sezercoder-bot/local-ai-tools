"""Passage retrieval from local text files."""

import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Passage:
    path: Path
    start: int
    end: int
    text: str


def read_passages(root: Path) -> list[Passage]:
    if not root.exists():
        raise ValueError(f"Search path does not exist: {root}")
    supported = {".txt", ".md"}
    if root.is_file():
        paths = [root]
    else:
        paths = sorted(path for path in root.rglob("*") if path.is_file() and not path.is_symlink())
    passages = []
    for path in paths:
        if path.suffix.lower() not in supported:
            continue
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeError as error:
            raise ValueError(f"Could not read {path} as UTF-8.") from error
        pending = []
        for line_number, line in enumerate([*lines, ""], 1):
            if line.strip():
                pending.append(line)
            elif pending:
                passages.append(Passage(path, line_number - len(pending), line_number - 1, "\n".join(pending)))
                pending.clear()
    return passages


def tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


def lexical_rank(query: str, passages: list[Passage]) -> list[tuple[float, Passage]]:
    words = set(tokens(query))
    documents = [Counter(tokens(passage.text)) for passage in passages]
    frequency = Counter(word for document in documents for word in document if word in words)
    weights = {word: math.log1p(len(documents) / count) for word, count in frequency.items()}
    ranked = []
    for passage, document in zip(passages, documents):
        score = sum(weights[word] * math.log1p(document[word]) for word in sorted(document.keys() & weights.keys()))
        if score:
            ranked.append((score, passage))
    return sorted(ranked, key=lambda result: result[0], reverse=True)


def unit_vector(vector: list[float], width: int) -> list[float]:
    if not isinstance(vector, list) or len(vector) != width or not width:
        raise ValueError("Embedding vectors must have the same nonzero dimension.")
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in vector):
        raise ValueError("Embedding vectors must contain finite numbers.")
    norm = math.hypot(*vector)
    if not norm:
        raise ValueError("The model returned a zero embedding vector.")
    return [value / norm for value in vector]


def semantic_rank(
    query: str,
    passages: list[Passage],
    embed: Callable[[list[str]], list[list[float]]],
    query_prefix: str = "",
    passage_prefix: str = "",
) -> list[tuple[float, Passage]]:
    if not passages:
        return []
    query_result = embed([query_prefix + query])
    if len(query_result) != 1 or not isinstance(query_result[0], list):
        raise ValueError("The embedding backend did not return a query vector.")
    width = len(query_result[0])
    query_vector = unit_vector(query_result[0], width)
    ranked = []
    for start in range(0, len(passages), 32):
        batch = passages[start:start + 32]
        vectors = embed([passage_prefix + passage.text for passage in batch])
        if len(vectors) != len(batch):
            raise ValueError("The embedding backend did not return one vector per passage.")
        for vector, passage in zip(vectors, batch):
            score = math.fsum(a * b for a, b in zip(query_vector, unit_vector(vector, width)))
            ranked.append((score, passage))
    return sorted(ranked, key=lambda result: result[0], reverse=True)


def sentence_embeddings(model_name: str) -> Callable[[list[str]], list[list[float]]]:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise ValueError("Sentence Transformers is unavailable. See CATALOG.md for installation.") from error
    model = SentenceTransformer(model_name, local_files_only=True, trust_remote_code=False)

    def embed(texts: list[str]) -> list[list[float]]:
        return model.encode(texts, convert_to_numpy=True, show_progress_bar=False).tolist()

    return embed

"""Loading the document corpus from disk.

The corpus is a folder of Markdown files, each with a small front matter
block between `---` lines. A document's identity is its path relative to the
corpus folder (its "source"), e.g. "handbook/pto-policy.md". Paths are
stable, human-readable and unique, which is exactly what you want from an ID
that ends up in citations and in eval sets.
"""

from dataclasses import dataclass, field
from pathlib import Path

# The repository's own corpus. src/ragservice/corpus.py -> repo root.
DEFAULT_CORPUS_DIR = Path(__file__).resolve().parents[2] / "corpus"


@dataclass(frozen=True)
class Document:
    source: str  # path relative to the corpus folder: the document's ID
    title: str
    text: str  # the body, without the front matter
    metadata: dict = field(default_factory=dict)


class CorpusError(Exception):
    pass


def parse_front_matter(raw: str) -> tuple[dict, str]:
    """Split a file into (metadata, body).

    Supports the small subset of YAML the corpus uses: `key: value` lines and
    inline lists like `tags: [a, b]`. Pulling in a full YAML parser for that
    would be one more dependency with surprising edge cases (YAML famously
    turns the country code NO into False).
    """
    if not raw.startswith("---\n"):
        return {}, raw
    end = raw.find("\n---\n", 4)
    if end == -1:
        raise CorpusError("front matter starts with --- but never ends")
    meta: dict = {}
    for line in raw[4:end].splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise CorpusError(f"bad front matter line: {line!r}")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            meta[key.strip()] = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = value.strip('"')
    return meta, raw[end + 5 :]


def load_document(path: Path, root: Path) -> Document:
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    source = path.relative_to(root).as_posix()
    title = meta.pop("title", None) or _first_heading(body) or source
    return Document(source=source, title=title, text=body.strip() + "\n", metadata=meta)


def load_corpus(root: Path | str = DEFAULT_CORPUS_DIR) -> list[Document]:
    """Every document under root, sorted by source so the order never
    depends on the filesystem."""
    root = Path(root)
    if not root.is_dir():
        raise CorpusError(f"corpus folder not found: {root}")
    paths = sorted(p for p in root.rglob("*.md") if p.name != "README.md")
    if not paths:
        raise CorpusError(f"no .md documents under {root}")
    return [load_document(p, root) for p in paths]


def _first_heading(body: str) -> str | None:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None

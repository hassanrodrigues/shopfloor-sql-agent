"""RAG index of one database: its tables (columns, keys, examples) and optional glossary terms.

Built without any LLM, once at startup, in an in-memory Qdrant with fastembed (ONNX, no torch).
"""

import functools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from fastembed import TextEmbedding
from qdrant_client import QdrantClient, models

from agent import db

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "fastembed"
COLLECTION = "docs"


@dataclass
class Doc:
    kind: str  # "table" or "term"
    name: str
    text: str  # what the prompt shows
    search_text: str  # what gets embedded; short, because the model reads ~128 tokens


def table_doc(table: db.Table) -> Doc:
    lines = [f"Tabela {table.name}: {table.description or ''}".strip(), "Colunas:"]
    for c in table.columns:
        notes = [c.data_type] + (["chave primária"] if c.primary_key else [])
        notes += [f"referencia {c.references}"] if c.references else []
        line = f"- {c.name} ({', '.join(notes)})"
        line += f": {c.description}" if c.description else ""
        line += f" Exemplos: {', '.join(c.examples)}" if c.examples else ""
        line += f" {c.format_note}" if c.format_note else ""
        lines.append(line)
    search = f"{table.name} {table.description or ''} " + " ".join(
        f"{c.name} {c.description or ''}" for c in table.columns
    )
    return Doc("table", table.name, "\n".join(lines), search)


def term_doc(term: dict[str, Any]) -> Doc:
    synonyms = ", ".join(term.get("sinonimos", []))
    text = (
        f"Termo do glossário: {term['termo']} (sinônimos: {synonyms})\n"
        f"Definição: {term['definicao'].strip()}\nSQL de referência:\n{term['sql'].strip()}"
    )
    return Doc("term", term["termo"], text, f"{term['termo']} {synonyms} {term['definicao']}")


@functools.cache  # one model per process, shared by every index (the BIRD eval builds 11)
def load_embedder() -> TextEmbedding:
    """From the local cache when it is there (no network at startup), otherwise download once.

    The ONNX memory arena is off: it saves ~40 MB and the index is tiny anyway.
    Deploy: download the model while building the Docker image, not when the server starts,
    because Hugging Face rate-limits the model listing (HTTP 429).
    """
    options: dict[str, Any] = {"cache_dir": str(CACHE_DIR), "enable_cpu_mem_arena": False}
    try:
        return TextEmbedding(EMBEDDING_MODEL, local_files_only=True, **options)
    except ValueError:
        return TextEmbedding(EMBEDDING_MODEL, **options)


def read_tables(database: str) -> list[db.Table]:
    """Tables, columns, keys, example values and format notes per column, read as agent_ro."""
    with db.connect(database) as conn:
        tables = db.read_schema(conn)
        for table in tables:
            for column in table.columns:
                column.examples = db.sample_values(conn, table.name, column.name)
                column.format_note = db.format_note(conn, table.name, column.name)
    return tables


class SchemaIndex:
    def __init__(self, tables: list[db.Table], glossary: dict[str, Any] | None = None) -> None:
        self.tables = {t.name: t for t in tables}
        self.reference_date: str | None = (glossary or {}).get("data_de_referencia")
        docs = [table_doc(t) for t in tables]
        docs += [term_doc(term) for term in (glossary or {}).get("termos", [])]
        self.embedder = load_embedder()
        vectors = [v.tolist() for v in self.embedder.embed([d.search_text for d in docs])]
        self.client = QdrantClient(":memory:")
        self.client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(
                size=len(vectors[0]), distance=models.Distance.COSINE
            ),
        )
        points = [
            models.PointStruct(id=i, vector=vector, payload=vars(doc))
            for i, (doc, vector) in enumerate(zip(docs, vectors, strict=True))
        ]
        self.client.upsert(COLLECTION, points=points)

    @classmethod
    def build(cls, database: str, glossary_path: Path | None = None) -> "SchemaIndex":
        """Read the schema and example values as agent_ro, then index them."""
        glossary = yaml.safe_load(glossary_path.read_text()) if glossary_path else None
        return cls(read_tables(database), glossary)

    @property
    def allowed_tables(self) -> set[str]:
        return set(self.tables)

    def search(self, question: str, tables: int = 4, terms: int = 3) -> list[Doc]:
        vector = next(iter(self.embedder.query_embed(question))).tolist()
        found = []
        for kind, limit in (("table", tables), ("term", terms)):
            only_kind = models.Filter(
                must=[models.FieldCondition(key="kind", match=models.MatchValue(value=kind))]
            )
            result = self.client.query_points(
                COLLECTION, query=vector, query_filter=only_kind, limit=limit
            )
            found += [Doc(**point.payload) for point in result.points if point.payload]
        return found + self.tables_used_by(found)

    def tables_used_by(self, docs: list[Doc]) -> list[Doc]:
        """Tables that the retrieved glossary formulas use but the search did not bring."""
        have = {d.name for d in docs if d.kind == "table"}
        terms = " ".join(d.text for d in docs if d.kind == "term")
        missing = [t for t in self.tables if t not in have and re.search(rf"\b{t}\b", terms)]
        return [table_doc(self.tables[t]) for t in missing]

    def describe(self, table: str) -> str:
        return table_doc(self.tables[table]).text

    def summary(self) -> str:
        """One line per table with its columns: enough for the router to judge scope."""
        return "\n".join(
            f"- {t.name}({', '.join(c.name for c in t.columns)}): {t.description or ''}".strip()
            for t in self.tables.values()
        )

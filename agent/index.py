"""Context of one database for the prompts: its tables (columns, keys, examples) and glossary terms.

CONTEXT_MODE picks how: full sends everything (small schemas, like the factory); rag searches an
in-memory Qdrant with fastembed (ONNX, no torch), for large schemas like BIRD; bm25 searches words.
fastembed and qdrant-client (the optional "rag" dependency group) are imported only by rag and bm25.
"""

import functools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from agent import db

if TYPE_CHECKING:
    from fastembed import SparseTextEmbedding, TextEmbedding
    from qdrant_client import models

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "fastembed"
COLLECTION = "docs"
# full: no search, every table and term goes to the prompt. rag: multilingual MiniLM embeddings.
# bm25: keyword search. The ablation in evals/ measured all three (accuracy and memory).
CONTEXT_MODES = ("full", "rag", "bm25")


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
def load_embedder() -> "TextEmbedding":
    """From the local cache when it is there (no network at startup), otherwise download once.

    The ONNX memory arena is off: it saves ~40 MB and the index is tiny anyway.
    Deploy with rag: download the model while building the Docker image, not at server start,
    because Hugging Face rate-limits the model listing (HTTP 429).
    """
    from fastembed import TextEmbedding

    options: dict[str, Any] = {"cache_dir": str(CACHE_DIR), "enable_cpu_mem_arena": False}
    try:
        return TextEmbedding(EMBEDDING_MODEL, local_files_only=True, **options)
    except ValueError:
        return TextEmbedding(EMBEDDING_MODEL, **options)


@functools.cache
def load_bm25() -> "SparseTextEmbedding":
    """BM25 with Portuguese stemming and stopwords: no neural model, only word lists."""
    from fastembed import SparseTextEmbedding

    options: dict[str, Any] = {"cache_dir": str(CACHE_DIR), "language": "portuguese"}
    try:
        return SparseTextEmbedding("Qdrant/bm25", local_files_only=True, **options)
    except ValueError:
        return SparseTextEmbedding("Qdrant/bm25", **options)


def read_tables(database: str) -> list[db.Table]:
    """Tables, columns, keys, example values and format notes per column, read as agent_ro."""
    with db.connect(database) as conn:
        tables = db.read_schema(conn)
        for table in tables:
            for column in table.columns:
                column.examples = db.sample_values(conn, table.name, column.name)
                column.format_note = db.format_note(conn, table.name, column.name)
    return tables


def sparse(vector: Any) -> "models.SparseVector":
    from qdrant_client import models

    return models.SparseVector(indices=vector.indices.tolist(), values=vector.values.tolist())


class SchemaIndex:
    def __init__(
        self,
        tables: list[db.Table],
        glossary: dict[str, Any] | None = None,
        mode: str = "rag",
    ) -> None:
        self.tables = {t.name: t for t in tables}
        self.reference_date: str | None = (glossary or {}).get("data_de_referencia")
        self.docs = [table_doc(t) for t in tables]
        self.docs += [term_doc(term) for term in (glossary or {}).get("termos", [])]
        self.mode = mode
        if mode == "full":
            return  # nothing to index: search returns every document
        from qdrant_client import QdrantClient, models

        self.client = QdrantClient(":memory:")
        texts = [d.search_text for d in self.docs]
        vectors: list[Any]
        if mode == "bm25":
            idf = models.SparseVectorParams(modifier=models.Modifier.IDF)
            self.client.create_collection(COLLECTION, {}, sparse_vectors_config={"bm25": idf})
            vectors = [{"bm25": sparse(v)} for v in load_bm25().embed(texts)]
        else:
            vectors = [v.tolist() for v in load_embedder().embed(texts)]
            size, cosine = len(vectors[0]), models.Distance.COSINE
            self.client.create_collection(
                COLLECTION, models.VectorParams(size=size, distance=cosine)
            )
        points = [
            models.PointStruct(id=i, vector=vector, payload=vars(doc))
            for i, (doc, vector) in enumerate(zip(self.docs, vectors, strict=True))
        ]
        self.client.upsert(COLLECTION, points=points)

    @classmethod
    def build(
        cls, database: str, glossary_path: Path | None = None, mode: str = "rag"
    ) -> "SchemaIndex":
        """Read the schema and example values as agent_ro, then index them."""
        glossary = yaml.safe_load(glossary_path.read_text()) if glossary_path else None
        return cls(read_tables(database), glossary, mode)

    @property
    def allowed_tables(self) -> set[str]:
        return set(self.tables)

    def search(self, question: str, tables: int = 4, terms: int = 3) -> list[Doc]:
        if self.mode == "full":
            return list(self.docs)
        from qdrant_client import models

        using = "bm25" if self.mode == "bm25" else None
        query: Any
        if using:
            query = sparse(next(iter(load_bm25().query_embed(question))))
        else:
            query = next(iter(load_embedder().query_embed(question))).tolist()
        found = []
        for kind, limit in (("table", tables), ("term", terms)):
            only_kind = models.Filter(
                must=[models.FieldCondition(key="kind", match=models.MatchValue(value=kind))]
            )
            result = self.client.query_points(
                COLLECTION, query=query, using=using, query_filter=only_kind, limit=limit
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

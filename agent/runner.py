"""Builds the agent once (model, RAG index, graph) and answers questions with it.

Shared by the CLI and the API, and later by the evals. Settings come from arguments or .env.
"""

import os
import threading
import time
from pathlib import Path
from typing import cast

from dotenv import load_dotenv

from agent.graph import build_graph
from agent.index import SchemaIndex
from agent.llm import LLM, ModelRefusal
from agent.nodes.router import REFUSED
from agent.record import RunRecord, build_record, save_record
from agent.state import Context, State

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GLOSSARY = ROOT / "knowledge" / "glossary.yaml"
RUNS_DIR = ROOT / "runs"


def glossary_path(value: str | None) -> Path | None:
    """The glossary is optional per database: "none" (or an empty value) means no glossary."""
    if value is None:
        return DEFAULT_GLOSSARY
    return None if value.strip().lower() in ("", "none") else Path(value)


class Agent:
    def __init__(
        self,
        model: str | None = None,
        database: str | None = None,
        glossary: str | None = None,
        index: SchemaIndex | None = None,
    ) -> None:
        """Pass index to use only some tables (the BIRD eval keeps one index per BIRD database)."""
        load_dotenv(ROOT / ".env")
        self.database: str = database or os.getenv("AGENT_DATABASE") or "factory"
        self.llm = LLM.from_config(model)
        retrieval = os.getenv("AGENT_RETRIEVAL", "dense")  # see agent/index.py RETRIEVALS
        self.index = index or SchemaIndex.build(
            self.database, glossary_path(glossary or os.getenv("AGENT_GLOSSARY")), retrieval
        )
        self.graph = build_graph()
        # ponytail: one question at a time keeps memory flat on a small VPS; drop it to go parallel
        self.lock = threading.Lock()

    def ask(
        self, question: str, hint: str | None = None, runs_dir: Path | None = RUNS_DIR
    ) -> RunRecord:
        """Answer one question and save its record (pass runs_dir=None to skip saving)."""
        context = Context(llm=self.llm, index=self.index, database=self.database)
        with self.lock:
            inputs: State = {"question": question, "hint": hint or ""}
            start = time.perf_counter()
            try:
                state = cast(State, self.graph.invoke(inputs, context=context))
            except ModelRefusal as refusal:
                # ponytail: calls made before the refusing node are not kept; rare, small cost
                state = {"route": "refused", "answer": REFUSED, "llm_calls": [refusal.call]}
            elapsed = time.perf_counter() - start
        record = build_record(question, state, self.llm, self.database, elapsed)
        if runs_dir:
            save_record(record, runs_dir)
        return record

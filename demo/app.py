"""Demo routes: the page, the cached answers of the ready questions, and the free question.

They are added to the API of agent/api.py, whose POST /ask keeps requiring X-API-Key.
Docker runs `uvicorn demo.app:app` (Dockerfile, docker-compose.yml).
"""

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agent.api import app
from agent.record import stopped_by
from agent.runner import Agent
from demo import limits

__all__ = ["app"]  # the API of agent/api.py with the demo routes: uvicorn runs demo.app:app
HERE = Path(__file__).resolve().parent
MAX_CHARS = 300
BUSY = threading.Lock()  # one free question at a time on the whole server
BUSY_MESSAGE = "Outra pergunta está sendo respondida agora. Tente de novo em alguns segundos."
ERROR_MESSAGE = (
    "Não consegui responder agora. Tente de novo mais tarde ou use as perguntas prontas."
)
SHOWN = (
    *("question", "route", "path", "sql", "columns", "rows", "model", "created_at"),
    *("input_tokens", "output_tokens", "cost_usd", "latency_s"),
)
log = logging.getLogger(__name__)


def view(record: dict[str, Any]) -> dict[str, Any]:
    """What the page shows of a run record: the answer without its SQL block, which is shown
    apart, and the layer that stopped the question when no SQL ran."""
    shown = {key: record[key] for key in SHOWN}
    answer = record["answer"].split("\n\nSQL usado:")[0]
    return shown | {"answer": answer, "layer": stopped_by(record)}


CACHE = json.loads((HERE / "cache.json").read_text())  # written by demo/build_cache.py
READY = [
    {key: entry[key] for key in ("id", "category", "label")} | view(entry["record"])
    for entry in CACHE
]


def client_ip(request: Request) -> str:
    """The connection's IP or, when CLIENT_IP_HEADER is set (CF-Connecting-IP behind Cloudflare),
    that header. Trusting it is only safe if the server accepts traffic from that proxy alone."""
    header = os.getenv("CLIENT_IP_HEADER")
    if header and request.headers.get(header):
        return request.headers[header]
    return request.client.host if request.client else "unknown"


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(HERE / "index.html")


@app.get("/demo/cache")
def ready_answers() -> list[dict[str, Any]]:
    """The ready questions with their pre-generated answers: no model call, no limits."""
    return READY


class FreeQuestion(BaseModel):
    question: str


@app.post("/demo/ask")
def free_question(body: FreeQuestion, request: Request) -> dict[str, Any]:
    """Checks, in order: size, one question at a time, questions per IP, daily token budget.
    A limit or a failure answers with a message in Portuguese (422, 429 or 503), never a 500."""
    question = body.question.strip()
    if not 3 <= len(question) <= MAX_CHARS:
        raise HTTPException(422, f"A pergunta precisa ter entre 3 e {MAX_CHARS} caracteres.")
    if not BUSY.acquire(blocking=False):
        raise HTTPException(429, BUSY_MESSAGE)
    try:
        return answer(question, client_ip(request), request.app.state.agent)
    except HTTPException:
        raise
    except Exception:
        log.exception("free question failed")
        raise HTTPException(503, ERROR_MESSAGE) from None
    finally:
        BUSY.release()


def answer(question: str, ip: str, agent: Agent) -> dict[str, Any]:
    budget = int(os.getenv("DAILY_TOKEN_BUDGET") or 0)  # unset: no free questions at all
    with limits.connect() as conn:
        refusal = limits.admit(conn, ip, budget)
    if refusal:
        raise HTTPException(429, refusal)
    record = agent.ask(question, runs_dir=None)  # free questions are not saved to disk
    with limits.connect() as conn:
        limits.spend(conn, record["input_tokens"] + record["output_tokens"])
    return view(dict(record))

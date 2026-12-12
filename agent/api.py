"""HTTP API: POST /ask answers a question, GET /health says it is up. Start with `uv run serve`.

Listens on 127.0.0.1 with 1 worker: the RAG index lives in this process. With API_KEY set,
/ask requires the X-API-Key header (the demo's front-end server is the only client).
"""

import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from agent.runner import Agent


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.agent = Agent()  # builds the index once, at startup
    yield


app = FastAPI(title="shopfloor-sql-agent", lifespan=lifespan)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class AskResponse(BaseModel):
    answer: str
    route: str
    sql: str | None
    columns: list[str]
    rows: list[list[Any]]
    path: list[str]
    input_tokens: int  # the demo's daily cap adds these up
    output_tokens: int
    cost_usd: float
    latency_s: float


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = os.getenv("API_KEY")
    if expected and not (x_api_key and secrets.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", dependencies=[Depends(require_api_key)])
def ask(body: AskRequest, request: Request) -> AskResponse:
    record = request.app.state.agent.ask(body.question)
    return AskResponse(**{field: record[field] for field in AskResponse.model_fields})


def main() -> None:
    host = os.getenv("API_HOST", "127.0.0.1")  # only this machine, unless set otherwise
    uvicorn.run(app, host=host, port=int(os.getenv("API_PORT", "8000")), workers=1)


if __name__ == "__main__":
    main()

"""API checks without the model or the database: API key on /ask, open /health, no torch."""

import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from agent.api import app

client = TestClient(app)  # used without `with`, so the startup (model and index) does not run
QUESTION = {"question": "Quantas placas foram feitas ontem?"}


def test_ask_without_key_is_rejected_when_api_key_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "segredo")
    assert client.post("/ask", json=QUESTION).status_code == 401


def test_ask_with_wrong_key_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "segredo")
    response = client.post("/ask", json=QUESTION, headers={"X-API-Key": "outra"})
    assert response.status_code == 401


def test_health_stays_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "segredo")
    assert client.get("/health").json() == {"status": "ok"}


def test_api_does_not_import_torch() -> None:
    """The API must stay light for a small VPS: embeddings run on ONNX, never on PyTorch."""
    code = (
        "import sys, agent.api\n"
        "heavy = {'torch', 'sentence_transformers'} & set(sys.modules)\n"
        "assert not heavy, heavy"
    )
    subprocess.run([sys.executable, "-c", code], check=True)

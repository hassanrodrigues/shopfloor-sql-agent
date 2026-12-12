"""Resident memory (RSS) of the API after startup, for each retrieval mode. Linux only.

No model is called: the index is built at startup, which is where retrieval costs memory.
Run: uv run python scripts/api_memory.py
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PORT = "8765"
MODES = ("dense", "bm25", "full")


def rss_mb(pid: int) -> float:
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    raise RuntimeError("VmRSS not found")


def measure(mode: str) -> float:
    env = os.environ | {"AGENT_RETRIEVAL": mode, "API_PORT": PORT}
    server = subprocess.Popen(
        [sys.executable, "-m", "agent.api"], env=env, stderr=subprocess.DEVNULL
    )
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1)
                return rss_mb(server.pid)
            except OSError:
                time.sleep(1)
        raise RuntimeError(f"API did not start with {mode}")
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    for mode in MODES:
        print(f"{mode}: {measure(mode):.0f} MB")

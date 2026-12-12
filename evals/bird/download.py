"""Download BIRD Mini-Dev (PostgreSQL) and load it into the `bird` database, readable by agent_ro.

Questions from Hugging Face at a pinned revision, databases from the zip the BIRD repository points
to. Everything stays in evals/bird/data/, out of git (CC BY-SA 4.0). python -m evals.bird.download
"""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv

from agent import db

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "evals" / "bird" / "data"
REVISION = "5b256b5a9c17478f06ed6912612e9a14d17065c8"  # Hugging Face commit of 2026-10-27
HF = f"https://huggingface.co/datasets/birdsql/bird_mini_dev/resolve/{REVISION}"
FILES = {  # saved as: (url, sha256)
    "questions.jsonl": (
        f"{HF}/data/mini_dev_postgresql.jsonl",  # sha256 from the dataset's data/manifest.json
        "ff8b561724d8e643bc906434e9e612cc43a782a385764f1c288ffe82c73cbc2c",
    ),
    "schemas.json": (  # which tables belong to each of the 11 databases
        f"{HF}/baseline_inference/schemas/postgresql.json",
        "32b57c6e29601c6b6da629f38472c63b057279a14c4bb2678a20d4663a1d0799",
    ),
    "minidev.zip": (  # 800 MB, published 2024-06-20; no official checksum, this is the one we got
        "https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip",
        "cc48ba16838204e4e214512030cb572eeb5f7bcdd999bae4b9b6ff12ec13b92f",
    ),
}
DUMP = "minidev/MINIDEV_postgresql/BIRD_dev.sql"  # pg_dump of the 11 databases, 1 GB, 75 tables

# Loaded under another name and renamed at the end: if `bird` exists, it is complete.
CREATE = """
DROP DATABASE IF EXISTS bird_loading;
CREATE DATABASE bird_loading OWNER factory_admin;
REVOKE ALL ON DATABASE bird_loading FROM PUBLIC;
GRANT CONNECT ON DATABASE bird_loading TO agent_ro;
"""
GRANTS = """
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO agent_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO agent_ro;
"""


def download(name: str) -> Path:
    """Download once into DATA and check the sha256 every time."""
    url, expected = FILES[name]
    path = DATA / name
    if not path.exists():
        part = path.with_suffix(".part")
        # curl because the zip server drops connections: -C - resumes where the last try stopped
        subprocess.run(["curl", "-fL", "-C", "-", "--retry", "5", "-o", part, url], check=True)
        part.rename(path)
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != expected:
        raise SystemExit(f"{name}: sha256 {digest} diferente do esperado {expected}")
    return path


def psql(user: str, database: str) -> list[str]:
    """psql inside the Postgres container, where local connections need no password."""
    container = ["docker", "compose", "exec", "-T", "db"]
    return [*container, "psql", "-v", "ON_ERROR_STOP=1", "-q", "-U", user, "-d", database]


def database_exists() -> bool:
    query = "SELECT 1 FROM pg_database WHERE datname = 'bird'"
    found = subprocess.run(
        [*psql("postgres", "postgres"), "-At", "-c", query],
        capture_output=True,
        text=True,
        check=True,
    )
    return found.stdout.strip() == "1"


def load(zip_path: Path) -> None:
    """Create the database as the superuser, then load the dump and grant SELECT as factory_admin."""
    subprocess.run(psql("postgres", "postgres"), input=CREATE, text=True, check=True)
    print("Carregando o dump...", flush=True)
    with (
        subprocess.Popen(
            [*psql("factory_admin", "bird_loading"), "-o", "/dev/null"], stdin=subprocess.PIPE
        ) as loader,
        zipfile.ZipFile(zip_path) as archive,
        archive.open(DUMP) as dump,
    ):
        assert loader.stdin  # set by stdin=PIPE
        for line in dump:  # streamed: the dump is never written to disk
            # Skip "ALTER TABLE ... OWNER TO <who made the dump>": that role doesn't exist here.
            if not (line.startswith(b"ALTER ") and b" OWNER TO " in line):
                loader.stdin.write(line)
    if loader.returncode != 0:
        raise SystemExit("Falha ao carregar o dump")
    subprocess.run(psql("factory_admin", "bird_loading"), input=GRANTS, text=True, check=True)
    rename = "ALTER DATABASE bird_loading RENAME TO bird"
    subprocess.run([*psql("postgres", "postgres"), "-c", rename], check=True)


def check_gold(questions: list[dict[str, Any]]) -> dict[str, Any]:
    """Run every gold SQL as agent_ro; the eval samples only the ones that run here."""
    results: dict[str, Any] = {}
    with db.connect("bird") as conn:
        for q in questions:
            try:
                _, rows = db.run_query(conn, q["SQL"])
                results[str(q["question_id"])] = {"rows": len(rows)}
            except psycopg.Error as error:
                results[str(q["question_id"])] = {"error": str(error).strip().splitlines()[0]}
    (DATA / "gold_check.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def main() -> None:
    load_dotenv(ROOT / ".env")
    DATA.mkdir(exist_ok=True)
    questions = [json.loads(line) for line in download("questions.jsonl").read_text().splitlines()]
    download("schemas.json")
    if not database_exists():
        zip_path = download("minidev.zip")
        load(zip_path)
        zip_path.unlink()  # the data lives in Postgres now; download again to reload
    results = check_gold(questions)
    failed = {k: v["error"] for k, v in results.items() if "error" in v}
    print(f"SQL gold: {len(results) - len(failed)} de {len(results)} rodam como agent_ro.")
    for question_id, error in failed.items():
        print(f"  {question_id}: {error}")


if __name__ == "__main__":
    main()

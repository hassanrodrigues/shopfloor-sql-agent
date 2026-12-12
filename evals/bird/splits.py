"""Fixed BIRD question ids: dev (30, to improve the agent) and test (100, the README number).

The agent is tuned looking only at dev; test is measured, never studied. Saved in splits.json
(ids only, no BIRD text). Made once with: python -m evals.bird.splits
"""

import json
import random
from pathlib import Path
from typing import Any

from evals.bird.download import DATA

SPLITS = Path(__file__).with_name("splits.json")
# Balanced by difficulty as far as possible: this revision has only 8 simple and 32 moderate.
TEST_SIZES = {"simple": 7, "moderate": 31, "challenging": 62}


def load_questions() -> list[dict[str, Any]]:
    return [json.loads(line) for line in (DATA / "questions.jsonl").read_text().splitlines()]


def make_splits(seed: int = 42) -> dict[str, list[int]]:
    questions = load_questions()
    # Dev = the phase 2b sample, drawn from the 499 questions whose gold ran then
    # (188 timed out before the database had statistics).
    dev = random.Random(seed).sample([q for q in questions if q["question_id"] != 188], 30)
    dev_ids = {q["question_id"] for q in dev}
    rest = [q for q in questions if q["question_id"] not in dev_ids]
    rng = random.Random(seed)
    test = []
    for level, size in TEST_SIZES.items():
        test += rng.sample([q for q in rest if q["difficulty"] == level], size)
    return {"dev": sorted(dev_ids), "test": sorted(q["question_id"] for q in test)}


def split_questions(name: str) -> list[dict[str, Any]]:
    ids = set(json.loads(SPLITS.read_text())[name])
    return [q for q in load_questions() if q["question_id"] in ids]


if __name__ == "__main__":
    splits = make_splits()
    assert not set(splits["dev"]) & set(splits["test"])
    SPLITS.write_text(json.dumps(splits, indent=1) + "\n")
    print({name: len(ids) for name, ids in splits.items()})

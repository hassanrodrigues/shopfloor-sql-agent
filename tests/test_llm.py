"""Cost of model calls from config/models.yaml, including Haiku 5.5's price for long prompts."""

import pytest

from agent.llm import LLMCall, call_cost_usd, load_settings


def call(input_tokens: int, output_tokens: int) -> LLMCall:
    return {
        "node": "x",
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_s": 0,
    }


def test_haiku_prompt_up_to_100k_uses_the_base_price() -> None:
    _, haiku = load_settings("haiku")
    assert call_cost_usd(call(100_000, 1_000_000), haiku) == pytest.approx(0.01 + 0.50)


def test_haiku_prompt_over_100k_pays_the_higher_price_on_the_whole_call() -> None:
    _, haiku = load_settings("haiku")
    assert call_cost_usd(call(100_001, 1_000_000), haiku) == pytest.approx(0.0500005 + 2.50)


def test_sonnet_has_one_price() -> None:
    _, sonnet = load_settings("sonnet")
    assert call_cost_usd(call(200_000, 100_000), sonnet) == pytest.approx(0.40 + 1.00)

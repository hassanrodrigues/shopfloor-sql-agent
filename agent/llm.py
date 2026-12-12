"""The chat model every node uses, chosen in config/models.yaml (Haiku by default).

Nodes call it through `LLM`, which also records tokens and latency of each call.
"""

import os
import time
from pathlib import Path
from typing import Any, TypedDict, TypeVar, cast

import yaml
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from pydantic import BaseModel

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "models.yaml"
Schema = TypeVar("Schema", bound=BaseModel)


class LLMCall(TypedDict):
    """One call to the model, as saved in the run record."""

    node: str
    input_tokens: int
    output_tokens: int
    latency_s: float


class ModelRefusal(Exception):
    """The model's safety layer declined the request (stop_reason "refusal")."""

    def __init__(self, node: str, call: LLMCall) -> None:
        super().__init__(f"{node}: the model refused the request")
        self.call = call


def refused(message: Any) -> bool:
    return (
        isinstance(message, AIMessage) and message.response_metadata.get("stop_reason") == "refusal"
    )


def load_settings(name: str | None = None) -> tuple[str, dict[str, Any]]:
    """Settings of a model by name; without a name, AGENT_MODEL or the default in models.yaml."""
    config = yaml.safe_load(CONFIG_PATH.read_text())
    name = name or os.getenv("AGENT_MODEL") or config["default"]
    if name not in config["models"]:
        raise ValueError(f"Unknown model {name!r}. Options: {', '.join(config['models'])}")
    return name, config["models"][name]


def create_chat_model(settings: dict[str, Any]) -> BaseChatModel:
    if settings["provider"] == "anthropic":
        # No temperature: Claude 5.5 models reject non-default values.
        return ChatAnthropic(
            model_name=settings["id"],
            effort=settings.get("effort"),
            max_tokens=settings["max_tokens"],  # type: ignore[call-arg]  # pydantic alias
        )
    if settings["provider"] == "ollama":
        from langchain_ollama import ChatOllama  # optional: imported only when chosen

        return ChatOllama(model=settings["id"], temperature=0, num_predict=settings["max_tokens"])
    raise ValueError(f"Unknown provider {settings['provider']!r}")


def call_cost_usd(call: LLMCall, settings: dict[str, Any]) -> float:
    """Price of one call. Past the long-prompt limit (Haiku 5.5), the whole call costs more."""
    prices = settings
    long_prompt = settings.get("long_prompt")
    if long_prompt and call["input_tokens"] > long_prompt["above_input_tokens"]:
        prices = long_prompt
    dollars = (
        call["input_tokens"] * prices["input_usd_per_mtok"]
        + call["output_tokens"] * prices["output_usd_per_mtok"]
    )
    return float(dollars) / 1_000_000


class LLM:
    def __init__(self, name: str, settings: dict[str, Any]) -> None:
        self.name = name
        self.settings = settings
        self.chat_model = create_chat_model(settings)

    @classmethod
    def from_config(cls, name: str | None = None) -> "LLM":
        return cls(*load_settings(name))

    def ask(
        self, node: str, messages: list[BaseMessage], tools: list[dict[str, Any]] | None = None
    ) -> tuple[AIMessage, LLMCall]:
        model = self.chat_model.bind_tools(tools) if tools else self.chat_model
        start = time.perf_counter()
        message = model.invoke(messages)
        if not isinstance(message, AIMessage):
            raise TypeError(f"{node}: expected an AIMessage, got {type(message).__name__}")
        if refused(message):
            raise ModelRefusal(node, self._record(node, message, start))
        return message, self._record(node, message, start)

    def ask_structured(
        self, node: str, messages: list[BaseMessage], schema: type[Schema]
    ) -> tuple[Schema, LLMCall]:
        """Answer in a fixed JSON shape (native structured output, no forced tool call)."""
        model = self.chat_model.with_structured_output(
            schema, method="json_schema", include_raw=True
        )
        start = time.perf_counter()
        result: Any = model.invoke(messages)
        if refused(result.get("raw")):
            raise ModelRefusal(node, self._record(node, result["raw"], start))
        if result.get("parsed") is None:
            error = result.get("parsing_error")
            raise ValueError(f"{node}: no valid {schema.__name__} in the answer ({error})")
        return cast(Schema, result["parsed"]), self._record(node, result["raw"], start)

    def cost_usd(self, calls: list[LLMCall]) -> float:
        return round(sum(call_cost_usd(call, self.settings) for call in calls), 6)

    @staticmethod
    def _record(node: str, message: AIMessage, start: float) -> LLMCall:
        usage = message.usage_metadata
        return {
            "node": node,
            "input_tokens": usage["input_tokens"] if usage else 0,
            "output_tokens": usage["output_tokens"] if usage else 0,
            "latency_s": round(time.perf_counter() - start, 3),
        }

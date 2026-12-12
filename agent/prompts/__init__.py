"""Prompt templates in Portuguese, one .md file per LLM node; $placeholders are filled in here."""

from pathlib import Path
from string import Template

FOLDER = Path(__file__).resolve().parent


def render(name: str, **values: str) -> str:
    return Template((FOLDER / f"{name}.md").read_text()).substitute(values)


def reference_note(reference_date: str | None) -> str:
    """Tell the model what "today" is, so "yesterday" and "last week" mean the right dates."""
    if reference_date:
        return (
            f"Hoje é {reference_date} (data de referência dos dados). Use essa data, e não "
            "CURRENT_DATE, para 'ontem', 'última semana', 'último mês' e afins."
        )
    return "Não há data de referência: para datas relativas, use CURRENT_DATE."

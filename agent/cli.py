"""Command line: `uv run ask "qual linha teve o pior FPY na última semana?"`.

Prints the answer, the path through the graph and the tokens, and saves the record in runs/.
"""

import argparse

from agent.runner import Agent


def main() -> None:
    parser = argparse.ArgumentParser(prog="ask", description="Pergunte sobre os dados da fábrica.")
    parser.add_argument("question", help="a pergunta, entre aspas")
    parser.add_argument("--model", help="haiku, sonnet ou local (padrão: AGENT_MODEL ou haiku)")
    parser.add_argument("--database", help="banco a consultar (padrão: AGENT_DATABASE ou factory)")
    parser.add_argument("--glossary", help="arquivo de glossário, ou 'none' para nenhum")
    args = parser.parse_args()

    record = Agent(args.model, args.database, args.glossary).ask(args.question)
    print(record["answer"])
    print(f"\nCaminho: {' → '.join(record['path'])}")
    print(
        f"Modelo: {record['model']} | tokens: {record['input_tokens']} entrada, "
        f"{record['output_tokens']} saída | US$ {record['cost_usd']:.5f} | "
        f"{record['latency_s']:.1f} s"
    )


if __name__ == "__main__":
    main()

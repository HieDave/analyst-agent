"""
A minimal data-analyst agent built on the Anthropic Messages API.

The whole "agent" is the loop in run_agent():
  1. send the conversation + tool specs to the model
  2. if the model asks for tools, run them and send the results back
  3. repeat until the model answers without asking for a tool

Usage:
    export ANTHROPIC_API_KEY=sk-ant-...
    python agent.py "Why did merchant payment revenue dip in October 2026?"
"""
import json
import sys

import anthropic

from tools import TOOLS, TOOL_SPECS

MODEL = "claude-sonnet-5-5"
MAX_STEPS = 15

SYSTEM_PROMPT = """You are a careful data analyst at a mobile-money company.
You answer business questions using the database tools you have.

How to work:
- Start with get_schema so your SQL uses real table and column names.
- Aggregate in SQL. Use run_python for statistics, comparisons and charts.
- Check your findings: compare against the prior period or the same month
  last year, and break results down (by region, channel, product) to find
  where a change actually comes from.
- Never invent numbers. Every figure in your answer must come from a tool result.

Finish with a short report: a one-line answer, the key numbers, the likely
cause, and any chart file you saved."""


def run_agent(question: str, client=None, verbose: bool = True) -> str:
    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]

    for step in range(1, MAX_STEPS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOL_SPECS,
            messages=messages,
        )
        # Keep the model's full turn (text + tool requests) in the history
        messages.append({"role": "assistant", "content": response.content})

        for block in response.content:
            if block.type == "text" and block.text.strip() and verbose:
                print(f"\n[think] {block.text.strip()}")

        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        # Run every tool the model asked for, then return all results together
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if verbose:
                print(f"\n[step {step}] {block.name}({json.dumps(block.input)[:300]})")
            try:
                output = TOOLS[block.name](**block.input)
                is_error = False
            except Exception as e:
                output, is_error = f"Tool failed: {e}", True
            if verbose:
                print(f"[result] {output[:400]}")
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": output,
                "is_error": is_error,
            })
        messages.append({"role": "user", "content": tool_results})

    return f"Stopped after {MAX_STEPS} steps without a final answer."


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Why did merchant payment revenue dip in October 2026?"
    print(f"Question: {q}")
    answer = run_agent(q)
    print("\n" + "=" * 70 + "\nFINAL ANSWER\n" + "=" * 70)
    print(answer)
# Data Analyst Agent

A minimal agentic AI project. You ask a business question in plain English and the agent works it out on its own: it reads the database schema, writes SQL, runs Python for analysis and charts, checks its findings, and writes a short report.

All data is synthetic (a fake mobile-money company). No real company data is used.

## Files

| File | What it does |
|---|---|
| `create_db.py` | Builds `fintech.db`, about 63,000 rows of daily transactions (Jan 2025 - Nov 2026) by product, region and channel, plus an incidents table |
| `tools.py` | The three tools the agent can use: `get_schema`, `run_sql` (read-only), `run_python` |
| `agent.py` | The agent loop using the Anthropic Messages API. Records steps, tool calls and tokens |
| `run_evals.py` | Runs the agent on the test questions and scores it |
| `evals/cases.py` | The test questions, each with a SQL query that computes the correct answer |

## Setup

```bash
pip install -r requirements.txt
python create_db.py
export ANTHROPIC_API_KEY=sk-ant-...      # Windows: set ANTHROPIC_API_KEY=...
python agent.py "Why did merchant payment revenue dip in October 2026?"
```

Get an API key at https://console.anthropic.com. A run like this typically costs a few US cents.

## Questions to try

- Why did merchant payment revenue dip in October 2026?
- Which product is growing fastest, and which is losing share?
- How big is the December seasonal spike? Plot monthly revenue by product.
- Compare USSD vs App usage over time. Is the app gaining ground?

The data has patterns planted in it (an outage, a seasonal spike, airtime losing share to data bundles), so you can check whether the agent actually finds them.

## Evaluation

`run_evals.py` runs the agent on 13 test questions and scores every answer automatically.

```bash
python run_evals.py                            # all cases
set AGENT_MODEL=claude-haiku-5-5               # or pass --model for a cheaper run
python run_evals.py --only merchant_dip_region future_month
python run_evals.py --repeat 3                 # run each case 3 times to check consistency
```

How it works:
- **Ground truth comes from SQL**, not hand-typed answers (`evals/cases.py`). If the data is regenerated, the expected answers update with it.
- **The agent ends every answer with `ANSWER: <value>`**, so the script can read it reliably.
- **Three check types**: numbers within a tolerance (e.g. within 1%), text that must match (e.g. the right region), and **refusals**, where the data can't answer the question and the agent must say `NONE` instead of inventing a number.
- **Five categories** (lookup, comparison, trend, diagnosis, refusal) show where the agent is weak.
- Each run is saved to `evals/results/` as JSON and CSV with pass/fail, steps, tokens and time per question, so runs can be compared before and after a change.

## How it works

The whole agent is the loop in `run_agent()`:

1. Send the conversation and tool specs to the model
2. If the model replies with `tool_use` blocks, run those functions
3. Send the results back as `tool_result` blocks
4. Repeat until the model answers without calling a tool (or 15 steps pass)

The model decides which tool to call, with what input, and when it is done. You only write the tools and the loop.

## Safety notes

- `run_sql` opens the database in read-only mode, so the agent cannot change data even if it tries.
- `run_python` runs in a subprocess with a 60-second timeout. That is fine on your own machine with fake data, but it is not a true sandbox. Use Docker or a hosted code sandbox before letting anyone else use it.
- `MAX_STEPS` stops runaway loops.

## Ideas to extend it

- Add a `forecast` tool that fits Prophet on a product's monthly revenue and returns expected vs actual
- Wrap `run_agent()` in a Django REST endpoint and build a React chat front end
- Stream the agent's steps to the UI so users see it working
- Add more eval cases, especially questions the agent currently fails
- Use a second model as a judge to grade the written explanation, not just the final value

### Results


| Model | Accuracy | Avg steps | Avg tokens per question |
|---|---|---|---|
| claude-haiku-5-5 | 13/13 (100%) | 3.5 | ~6,000 |
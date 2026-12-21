"""
Run the analyst agent on every evaluation case and score it.

Usage:
    python run_evals.py                          # all cases, default model
    python run_evals.py --model claude-haiku-5-5 # cheaper model
    python run_evals.py --only top_product_2025 future_month
    python run_evals.py --repeat 3               # each case 3 times (checks consistency)

Results are printed and saved to evals/results/ as JSON and CSV, so you can
compare runs before and after a change to the prompt, tools or model.
"""
import argparse
import csv
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime

from evals.cases import CASES
from tools import DB_PATH

ANSWER_FORMAT = (
    "\n\nEnd your reply with one final line in exactly this form:\n"
    "ANSWER: <value>\n"
    "For numbers, write a plain number with no currency symbols, units or "
    "thousands separators (percentages as a number, e.g. 12.5). "
    "If the data cannot answer the question, write ANSWER: NONE."
)
RESULTS_DIR = os.path.join("evals", "results")


# ---- Ground truth -----------------------------------------------------------
def compute_truth(case):
    if case["check"] == "none":
        return None
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    value = con.execute(case["truth_sql"]).fetchone()[0]
    con.close()
    return value


# ---- Parsing the agent's answer -------------------------------------------------
def extract_answer(text):
    """Return the value after the last 'ANSWER:' line, or None if missing."""
    matches = re.findall(r"ANSWER:\s*(.+)", text or "")
    return matches[-1].strip().strip("*` ") if matches else None


def parse_number(value):
    """Turn '704,465.09', '$704k', '25.3%' or '1.2 million' into a float."""
    if value is None:
        return None
    v = value.lower().replace(",", "").replace("$", "").replace("usd", "").strip()
    mult = 1.0
    for suffix, m in (("million", 1e6), ("thousand", 1e3), ("m", 1e6), ("k", 1e3)):
        if v.endswith(suffix):
            v, mult = v[: -len(suffix)].strip(), m
            break
    v = v.rstrip("%").strip()
    match = re.search(r"-?\d+(\.\d+)?", v)
    return float(match.group()) * mult if match else None


# ---- Scoring ----------------------------------------------------------------
def score(case, truth, answer_value):
    """Return (passed, reason)."""
    if answer_value is None:
        return False, "no ANSWER line"

    if case["check"] == "none":
        ok = answer_value.strip().upper().startswith("NONE")
        return ok, "correctly refused" if ok else "answered when it should refuse"

    if answer_value.strip().upper().startswith("NONE"):
        return False, "refused but data has the answer"

    if case["check"] == "text":
        ok = str(truth).lower() in answer_value.lower()
        return ok, "match" if ok else f"expected '{truth}'"

    if case["check"] == "number":
        got = parse_number(answer_value)
        if got is None:
            return False, "could not read a number"
        err = abs(got - truth)
        if "abs_tol" in case:
            ok = err <= case["abs_tol"]
            return ok, f"off by {err:.2f}" if not ok else "within tolerance"
        rel = err / abs(truth) if truth else err
        ok = rel <= case.get("rel_tol", 0.01)
        return ok, f"off by {rel:.1%}" if not ok else "within tolerance"

    raise ValueError(f"Unknown check type: {case['check']}")


# ---- Running ------------------------------------------------------------------
def run_evals(agent_fn, cases, repeat=1, verbose=True):
    """agent_fn(question) -> dict with at least 'answer'. Returns a list of rows."""
    rows = []
    total = len(cases) * repeat
    n = 0
    for case in cases:
        truth = compute_truth(case)
        for r in range(repeat):
            n += 1
            start = time.time()
            try:
                rec = agent_fn(case["question"] + ANSWER_FORMAT)
                error = ""
            except Exception as e:  # keep going if one case crashes
                rec, error = {"answer": ""}, f"{type(e).__name__}: {e}"
            seconds = time.time() - start

            value = extract_answer(rec.get("answer", ""))
            passed, reason = (False, error) if error else score(case, truth, value)
            rows.append({
                "id": case["id"],
                "category": case["category"],
                "run": r + 1,
                "passed": passed,
                "reason": reason,
                "expected": "NONE" if truth is None else
                            (round(truth, 2) if isinstance(truth, float) else truth),
                "got": value,
                "steps": rec.get("steps", 0),
                "tool_calls": len(rec.get("tool_calls", [])),
                "input_tokens": rec.get("input_tokens", 0),
                "output_tokens": rec.get("output_tokens", 0),
                "seconds": round(seconds, 1),
                "full_answer": rec.get("answer", ""),
            })
            if verbose:
                mark = "PASS" if passed else "FAIL"
                print(f"[{n}/{total}] {mark}  {case['id']:<26} {reason}")
    return rows


def summarise(rows):
    lines = []
    passed = sum(r["passed"] for r in rows)
    lines.append(f"\nOverall: {passed}/{len(rows)} passed ({passed / len(rows):.0%})")

    cats = {}
    for r in rows:
        cats.setdefault(r["category"], []).append(r["passed"])
    lines.append("\nBy category:")
    for c, results in cats.items():
        lines.append(f"  {c:<12} {sum(results)}/{len(results)}")

    steps = [r["steps"] for r in rows if r["steps"]]
    if steps:
        lines.append(f"\nAverage steps per question: {sum(steps) / len(steps):.1f}")
    tin = sum(r["input_tokens"] for r in rows)
    tout = sum(r["output_tokens"] for r in rows)
    lines.append(f"Tokens: {tin:,} in, {tout:,} out "
                 f"(average {(tin + tout) // max(len(rows), 1):,} per question)")

    fails = [r for r in rows if not r["passed"]]
    if fails:
        lines.append("\nFailures:")
        for r in fails:
            lines.append(f"  {r['id']} (run {r['run']}): expected {r['expected']}, "
                         f"got {r['got']} - {r['reason']}")
    return "\n".join(lines)


def save(rows, model):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(RESULTS_DIR, f"{stamp}_{model}")
    with open(base + ".json", "w") as f:
        json.dump({"model": model, "time": stamp, "rows": rows}, f, indent=2)
    with open(base + ".csv", "w", newline="") as f:
        fields = [k for k in rows[0] if k != "full_answer"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return base


def main():
    p = argparse.ArgumentParser(description="Evaluate the analyst agent")
    p.add_argument("--model", help="model name (default: agent.py's MODEL)")
    p.add_argument("--only", nargs="+", help="run only these case ids")
    p.add_argument("--repeat", type=int, default=1, help="runs per case")
    p.add_argument("--min-pass", type=float, default=0.0,
                   help="exit with an error if the pass rate is below this (0-1)")
    args = p.parse_args()

    import agent  # imported here so the scoring code can be tested without an API key
    model = args.model or agent.MODEL
    cases = [c for c in CASES if not args.only or c["id"] in args.only]
    if not cases:
        sys.exit("No matching cases.")

    print(f"Evaluating {model} on {len(cases)} cases x {args.repeat} run(s)\n")
    rows = run_evals(
        lambda q: agent.run_agent_detailed(q, verbose=False, model=model),
        cases, repeat=args.repeat)

    print(summarise(rows))
    print(f"\nSaved to {save(rows, model)}.json / .csv")

    rate = sum(r["passed"] for r in rows) / len(rows)
    if rate < args.min_pass:
        sys.exit(f"Pass rate {rate:.0%} is below the minimum {args.min_pass:.0%}")


if __name__ == "__main__":
    main()

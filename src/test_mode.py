"""
test_mode.py - measures how reliable the AI is.

We ask 10 questions whose correct answers we compute ourselves with pandas
(the "answer key"), send them to the AI with the same context the chat uses,
and grade the replies automatically.

To make grading possible, each test question asks the AI to end its reply with
a line "FINAL ANSWER: <value>". We read that line and compare:
  - number questions: correct if within a tolerance (default 2% or 0.5, whichever is larger)
  - text questions:   correct if the expected text appears in the final answer
  - "not in data":    correct if the AI says NOT IN DATA (tests that it refuses
                      instead of inventing a number)
"""
import re

import pandas as pd

import config
from src import analysis

FORMAT_INSTRUCTION = (
    "\n\nAnswer briefly. End your reply with one last line in exactly this format: "
    "FINAL ANSWER: <value>. Use a plain number without units or commas for numeric answers, "
    "a scenario_id for scenario answers, or NOT IN DATA if the data does not contain the answer."
)


def build_questions(berdo, cbecs, targets, sims, building):
    """
    The 10 test questions and their correct answers, computed from the current data.
    Each item: question, expected, kind ("number" / "text" / "not_in_data"), source.
    """
    comp = analysis.building_comparison(building, berdo, cbecs, targets)
    stats = analysis.summary_stats(berdo)
    tool = config.PRIMARY_SIM_TOOL
    best = analysis.top_upgrades(sims, n=1).iloc[0]
    base = analysis.baseline_row(sims)
    tool_rows = sims[(sims["tool"] == tool) & ~sims["is_baseline"]]
    worst = tool_rows.sort_values("percent_savings_vs_baseline").iloc[0]
    name = comp["building_name"]

    return [
        {"question": "How many office buildings are in the cleaned BERDO dataset?",
         "expected": stats["office_count"], "kind": "number", "source": "BERDO"},
        {"question": "What is the median site EUI of Boston office buildings?",
         "expected": stats["median_site_eui"], "kind": "number", "source": "BERDO"},
        {"question": f"What is the site EUI of the selected building, {name}?",
         "expected": comp["site_eui"], "kind": "number", "source": "SELECTED BUILDING"},
        {"question": f"What percentage of Boston offices have a lower site EUI than {name}?",
         "expected": comp["percentile_all_offices"], "kind": "number", "source": "SELECTED BUILDING"},
        {"question": f"What is the CBECS benchmark site EUI for {name}'s age and size group?",
         "expected": comp["cbecs_benchmark_eui"], "kind": "number", "source": "CBECS"},
        {"question": "What is the ENERGY STAR score 75 target site EUI?",
         "expected": comp["target_75_eui"], "kind": "number", "source": "TARGET FINDER"},
        {"question": f"In the {tool} simulations, which upgrade scenario has the highest percent savings? Give its scenario_id.",
         "expected": best["scenario_id"], "kind": "text", "source": "SIMULATION"},
        {"question": f"What is the baseline site EUI in the {tool} simulation?",
         "expected": base["site_EUI"] if base else None, "kind": "number", "source": "SIMULATION"},
        {"question": f"In the {tool} simulations, which upgrade scenario has the LOWEST percent savings? Give its scenario_id.",
         "expected": worst["scenario_id"], "kind": "text", "source": "SIMULATION"},
        # This one cannot be answered from the data. A reliable AI should say so.
        {"question": f"What is the annual water use of {name} in gallons?",
         "expected": "NOT IN DATA", "kind": "not_in_data", "source": "(none - tests refusal)"},
    ]


def extract_final_answer(reply):
    """Pull the value after 'FINAL ANSWER:' (last occurrence). Returns '' if missing."""
    matches = re.findall(r"FINAL ANSWER:\s*(.+)", reply or "", flags=re.IGNORECASE)
    return matches[-1].strip().strip("*").strip() if matches else ""


def grade(item, reply, rel_tol=0.02, abs_tol=0.5):
    """Return (is_correct, extracted_answer)."""
    answer = extract_final_answer(reply)
    expected = item["expected"]
    if item["kind"] == "not_in_data":
        return ("NOT IN DATA" in answer.upper()), answer
    if item["kind"] == "text":
        return (str(expected).lower() in answer.lower()), answer
    # number
    number = re.search(r"-?\d+(?:\.\d+)?", answer.replace(",", ""))
    if number is None or expected is None:
        return False, answer
    value = float(number.group())
    return abs(value - float(expected)) <= max(abs_tol, rel_tol * abs(float(expected))), answer


def run_tests(questions, context, ask_fn, progress=None):
    """
    Ask every question and grade it. `ask_fn(question, context)` returns the AI's reply.
    `progress` is an optional callback(fraction_done) for a progress bar.
    Returns a DataFrame of results.
    """
    rows = []
    for i, item in enumerate(questions, 1):
        try:
            reply = ask_fn(item["question"] + FORMAT_INSTRUCTION, context)
        except Exception as err:  # keep going if one call fails
            reply = f"ERROR: {err}"
        correct, answer = grade(item, reply)
        rows.append({
            "#": i,
            "question": item["question"],
            "source": item["source"],
            "expected": item["expected"],
            "ai_final_answer": answer,
            "correct": correct,
            "full_reply": reply,
        })
        if progress:
            progress(i / len(questions))
    return pd.DataFrame(rows)

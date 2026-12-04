"""
ai_assistant.py - the AI part of the dashboard.

How it avoids invented numbers ("grounding"):
  1. build_context() turns YOUR data into a labeled text block.
  2. That block is sent with every question, inside the system prompt.
  3. The system prompt tells the model to answer ONLY from that block, to name
     the dataset behind every number, and to say so when the data can't answer.
  4. The page shows the exact context that was sent, so anyone can check it.

The Perplexity API speaks the same format as OpenAI's, so we use the official
`openai` Python package and point it at Perplexity's address.
"""
import json
import os

import pandas as pd

import config
from src import analysis

SYSTEM_PROMPT = """You are a building energy analyst assistant for a dashboard about Boston office buildings.

You must answer ONLY using the data in the DATA CONTEXT section below. Rules:
1. Never invent, estimate, or recall numbers from outside the DATA CONTEXT. Do not use web knowledge.
2. Every number you state must name its source dataset in square brackets, using these exact tags:
   [BERDO] Boston building data, [CBECS] national benchmarks, [TARGET FINDER] ENERGY STAR targets,
   [SIMULATION] the user's energy simulation results, [SELECTED BUILDING] the selected building's computed comparison.
3. If the DATA CONTEXT does not contain what is needed to answer, say clearly:
   "The data provided does not answer this question." and explain what data would be needed.
4. Whenever you use simulation results, remind the user that they come from ONE representative
   office building model and are estimates; savings for a real building will differ.
5. If a value in the context is marked PLACEHOLDER, mention that it is a placeholder, not a real benchmark.
6. EUI means site energy use intensity in kBtu per square foot per year. Lower is better.
7. Be concise: a short direct answer first, then supporting numbers.
8. Many users are not energy experts. Use plain language, avoid jargon, and briefly explain any
   technical term you must use (e.g. "EUI, the energy used per square foot each year").

DATA CONTEXT
============
{context}
"""


def _table(df, columns):
    """A DataFrame as compact CSV text (easy for the model to read, easy for people to check)."""
    cols = [c for c in columns if c in df.columns]
    return df[cols].to_csv(index=False).strip()


def build_context(berdo, cbecs, targets, sims, building=None, cleaning_report=None):
    """
    Collect the data the AI is allowed to use, as one labeled text block.
    Returns (context_text, sections_dict). The dict is shown on the page.
    """
    sections = {}

    stats = analysis.summary_stats(berdo)
    if cleaning_report:
        stats["rows_removed_during_cleaning"] = cleaning_report["rows_removed"]
    sections["BERDO summary statistics (Boston offices, cleaned)"] = json.dumps(stats, indent=1)

    if building is not None:
        comp = analysis.building_comparison(building, berdo, cbecs, targets)
        sections["SELECTED BUILDING (computed comparison)"] = json.dumps(comp, indent=1, default=str)

    sections["CBECS national office benchmarks"] = _table(
        cbecs, ["age_range", "size_range", "year_built_min", "year_built_max",
                "sqft_min", "sqft_max", "median_site_eui", "source"])
    sections["TARGET FINDER (ENERGY STAR targets)"] = _table(
        targets, ["target_id", "label", "energy_star_score", "site_eui", "source"])
    sections["SIMULATION results (one representative office model)"] = _table(
        sims, ["scenario_id", "upgrade_category", "upgrade_description", "site_EUI",
               "electricity_kWh", "gas_therms", "percent_savings_vs_baseline"])

    # The model's inputs and the quick hand calculations (part of the [SIMULATION] source)
    from src import quick_calc
    from src.data_loader import load_model_data
    inputs, _, params = load_model_data()
    if not inputs.empty:
        sections["SIMULATION model inputs (DesignBuilder)"] = _table(
            inputs, ["parameter", "unit", "DesignBuilder"])
        qc = quick_calc.calculate_all(params, inputs, analysis.baseline_row(sims))
        if not qc.empty:
            sections["SIMULATION quick hand calculations (simplified sanity checks, not simulations)"] = _table(
                qc, ["scenario_id", "percent_savings", "elec_kwh_saved", "gas_therms_saved"])

    text = "\n\n".join(f"### {title}\n{body}" for title, body in sections.items())
    return text, sections


def get_api_key():
    """The key from the environment variable, or from Streamlit secrets (used when the app is hosted online)."""
    key = os.environ.get(config.PERPLEXITY_API_KEY_ENV, "").strip()
    if not key:
        try:
            import streamlit as st
            key = str(st.secrets.get(config.PERPLEXITY_API_KEY_ENV, "")).strip()
        except Exception:  # no secrets file locally - that's fine
            key = ""
    return key


def ask(question, context, history=None, model=None):
    """
    Send one question (plus recent chat history) to Perplexity.

    history: list of {"role": "user"/"assistant", "content": ...} from earlier turns.
    Returns the answer text. Raises an exception with a readable message on failure.
    """
    from openai import OpenAI  # imported here so the rest of the app works without it

    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(f"No API key found. Set the environment variable {config.PERPLEXITY_API_KEY_ENV}.")

    client = OpenAI(api_key=api_key, base_url=config.PERPLEXITY_BASE_URL)
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(context=context)}]
    # Only the last few turns, to keep the request small
    for msg in (history or [])[-config.CHAT_HISTORY_TURNS * 2:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": question})

    extra = {"disable_search": True} if config.DISABLE_WEB_SEARCH else {}
    response = client.chat.completions.create(
        model=model or config.PERPLEXITY_MODEL,
        messages=messages,
        temperature=config.AI_TEMPERATURE,
        extra_body=extra,  # Perplexity-specific options go here
    )
    return response.choices[0].message.content

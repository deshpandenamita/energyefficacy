"""
Ask a question - the AI assistant, made simple.

Visitors can click a suggested question or type their own. Every question is
sent together with a block of the dashboard's data (the "context"), and each
answer has a "Where do these numbers come from?" section showing that data.

The second tab (for experts) runs the 10-question reliability test.
"""
import streamlit as st

import config
from src import ai_assistant, test_mode
from src.ui import building_picker, load_data_or_stop

berdo, report, cbecs, targets, sims = load_data_or_stop()

from src.theme import hero  # noqa: E402

hero("Ask a question", "Ask in plain English. The assistant answers <b>only from this dashboard's data</b> and "
     "says so when the data can't answer.", kicker="AI assistant", art=None)

building = building_picker(berdo, key="ai", label="Building the question is about (optional context)")
context, sections = ai_assistant.build_context(berdo, cbecs, targets, sims, building, report)
has_key = bool(ai_assistant.get_api_key())
if not has_key:
    st.warning("The assistant isn't switched on yet: it needs an API key (see README, step 2). "
               "Everything else in the dashboard works without it.")

chat_tab, test_tab = st.tabs(["Chat", "For experts: reliability test"])

# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------
with chat_tab:
    if "chat" not in st.session_state:
        st.session_state.chat = []  # list of {"role", "content", "context"}

    # Suggested questions: one click asks them
    suggestions = [
        "How does this building compare to similar offices?",
        "Which upgrade saves the most energy?",
        "Is this building better than the typical US office?",
        "What would make this building more efficient?",
    ]
    def use_suggestion():
        # Runs when a chip is clicked: remember the question, then un-select the chip
        # so the same suggestion can be clicked again later.
        st.session_state.pending_question = st.session_state.suggested
        st.session_state.suggested = None

    st.pills("Try a question", suggestions, selection_mode="single", key="suggested",
             on_change=use_suggestion, disabled=not has_key)
    typed = st.chat_input("Type your own question…", disabled=not has_key)
    question = typed or st.session_state.pop("pending_question", None)

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("context"):
                with st.expander("Where do these numbers come from?"):
                    st.code(msg["context"], language=None)

    if question:
        with st.chat_message("user"):
            st.markdown(question)
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat]
        with st.chat_message("assistant"):
            with st.spinner("Looking at the data…"):
                try:
                    answer = ai_assistant.ask(question, context, history)
                except Exception as err:
                    answer = f"Sorry, something went wrong reaching the AI service: {err}"
            st.markdown(answer)
            with st.expander("Where do these numbers come from?"):
                st.code(context, language=None)
        st.session_state.chat.append({"role": "user", "content": question})
        st.session_state.chat.append({"role": "assistant", "content": answer, "context": context})

    if st.session_state.chat and st.button("Start a new conversation"):
        st.session_state.chat = []
        st.rerun()

    with st.expander("What data can the assistant see?"):
        for title, body in sections.items():
            st.markdown(f"**{title}**")
            st.code(body, language=None)

# ---------------------------------------------------------------------------
# Reliability test (for the course report)
# ---------------------------------------------------------------------------
with test_tab:
    st.write("Each question has a correct answer computed directly from the data (the answer key). The AI "
             "must end its reply with `FINAL ANSWER: <value>`, graded automatically: numbers within 2% (or 0.5) "
             "count as correct. Question 10 cannot be answered from the data; the correct response is to say so. "
             "Questions use the building selected above.")
    questions = test_mode.build_questions(berdo, cbecs, targets, sims, building)
    with st.expander("Answer key"):
        st.dataframe([{"#": i, "question": q["question"], "expected": str(q["expected"]), "source": q["source"]}
                      for i, q in enumerate(questions, 1)], hide_index=True, width="stretch")

    if st.button("Run the 10-question test", type="primary", disabled=not has_key):
        bar = st.progress(0.0, text="Asking questions…")
        results = test_mode.run_tests(
            questions, context, ask_fn=lambda q, ctx: ai_assistant.ask(q, ctx),
            progress=lambda f: bar.progress(f, text=f"Asking questions… {int(f * 10)}/10"))
        bar.empty()
        st.session_state.test_results = results

    results = st.session_state.get("test_results")
    if results is not None:
        st.metric("Score", f"{int(results['correct'].sum())} / {len(results)}", border=True,
                  help=f"Model: {config.PERPLEXITY_MODEL}")
        table = results.drop(columns="full_reply").copy()
        table["correct"] = table["correct"].map({True: "✅ correct", False: "❌ wrong"})
        table["expected"] = table["expected"].astype(str)
        st.dataframe(table, hide_index=True, width="stretch")
        st.download_button("Download results (CSV)", results.to_csv(index=False),
                           file_name=f"ai_test_results_{config.PERPLEXITY_MODEL}.csv", mime="text/csv")
        for _, r in results.iterrows():
            with st.expander(f"Q{r['#']} full reply ({'correct' if r['correct'] else 'wrong'})"):
                st.markdown(r["full_reply"])
        st.caption("Automatic grading can be wrong too. Read the full replies and note corrections in your report.")

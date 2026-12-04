"""
app.py - starting point of the dashboard. Run with:   streamlit run app.py

This file only does three things:
  1. sets the page title/icon/layout once,
  2. defines the menu (which pages exist, their names and icons, and their order),
  3. adds the glossary to the sidebar of every page.

Each page's content lives in its own file in the /views folder.
The menu has two parts:
  - the main pages, written in plain language for anyone, and
  - "For experts": simulation details and data methods (for the course report).
"""
import streamlit as st

from src.theme import apply_theme
from src.ui import glossary_sidebar

st.set_page_config(page_title="Boston Office Energy", page_icon="🏢", layout="wide",
                   initial_sidebar_state="collapsed")  # glossary stays one click away (☰)
apply_theme()  # fonts, cards, hero banner, phone layout (src/theme.py)

main_pages = [
    st.Page("views/home.py", title="Home", icon=":material/home:", default=True),
    st.Page("views/check_building.py", title="Check a building", icon=":material/search:"),
    st.Page("views/upgrade_model.py", title="Upgrade the model (3D)", icon=":material/view_in_ar:"),
    st.Page("views/citywide.py", title="Citywide retrofit tool", icon=":material/map:"),
    st.Page("views/boston_overview.py", title="Boston at a glance", icon=":material/location_city:"),
    st.Page("views/save_energy.py", title="Ways to save energy", icon=":material/savings:"),
    st.Page("views/ask_ai.py", title="Ask a question", icon=":material/chat:"),
    st.Page("views/report.py", title="Get a report", icon=":material/description:"),
]
expert_pages = [
    st.Page("views/simulation_details.py", title="Simulation details", icon=":material/science:"),
    st.Page("views/data_methods.py", title="Data & methods", icon=":material/dataset:"),
]

page = st.navigation({"": main_pages, "For experts": expert_pages}, position="top")
glossary_sidebar()
page.run()

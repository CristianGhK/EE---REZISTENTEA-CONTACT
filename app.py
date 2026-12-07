"""Streamlit Community Cloud & local entrypoint for the Echipamente Electrice L4 Virtual Lab."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import streamlit as st

from contact_lab.ui import run_app

st.set_page_config(
    page_title="Stand Contacte Electrice L4 · Electrical Contact Lab",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

run_app()

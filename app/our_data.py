"""The Our data tab: where the numbers come from, what's left out, how to use them."""

import streamlit as st

from app import view
from pipeline.build_reference import REFERENCE_TERMS

st.title("Our data")
with st.columns([2, 1])[0]:                      # a readable line length on wide screens
    with st.container(key="bvb-ourdata"):        # thin lines between sections (app/style.py)
        st.markdown(view.our_data_text(len(REFERENCE_TERMS)))

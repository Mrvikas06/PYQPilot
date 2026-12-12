"""Shared Streamlit layout, spacing, and UX helper functions."""

import streamlit as st


def apply_base_layout() -> None:
    """Apply consistent spacing and readable layout styling across pages."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1180px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

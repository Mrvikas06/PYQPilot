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
        @media (max-width: 768px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
                padding-top: 1rem;
            }
            h1 {
                font-size: 1.65rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_empty_state(title: str, hint: str) -> None:
    """Render a clear, helpful empty-state message with next-step guidance."""
    st.info(f"**{title}** — {hint}")


def friendly_ollama_error(exc: Exception) -> str:
    """Convert raw Ollama/network errors into short, actionable guidance."""
    msg = str(exc).lower()
    if "timed out" in msg or "timeout" in msg:
        return "Local model timed out. Try a smaller model or raise OLLAMA_TIMEOUT_SECONDS in .env."
    if "connection" in msg or "reach" in msg or "refused" in msg:
        return "Ollama appears offline. Start Ollama locally and verify OLLAMA_BASE_URL in .env."
    return f"Local model error: {exc}"

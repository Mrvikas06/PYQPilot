"""PYQPilot Streamlit entrypoint."""

import streamlit as st


def main() -> None:
    """Render the PYQPilot home shell."""
    st.set_page_config(page_title="PYQPilot", page_icon="📘", layout="wide")
    st.title("PYQPilot")
    st.caption("Local-first B.Tech CSE study agent (Gurugram University — 5th Sem)")
    st.info("Use the sidebar to upload previous year papers and review extracted questions.")


if __name__ == "__main__":
    main()

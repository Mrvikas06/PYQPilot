"""Shared editorial sunset theme, layout, and UX helpers for PYQPilot."""

import streamlit as st

EDITORIAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;1,6..72,400&display=swap');

:root {
    --pp-orange: #FA500F;
    --pp-orange-deep: #D9420A;
    --pp-sun-500: #F77F00;
    --pp-sun-300: #FDB813;
    --pp-yellow: #FFD93D;
    --pp-cream: #FFF6DC;
    --pp-cream-soft: #FFFBF0;
    --pp-cream-deep: #FCEBC0;
    --pp-beige-deep: #E5D2A3;
    --pp-canvas: #FFFEFC;
    --pp-ink: #1A1816;
    --pp-ink-soft: #3D3833;
    --pp-steel: #665E55;
    --pp-hairline: #E8E2D8;
    --pp-hairline-strong: #D1C9BC;
    --pp-code-bg: #181615;
    --pp-font-display: 'PP Editorial Old', 'Newsreader', Georgia, 'Times New Roman', serif;
    --pp-font-sans: 'Inter', ui-sans-serif, system-ui, -apple-system, sans-serif;
    --pp-font-mono: 'JetBrains Mono', 'SF Mono', Menlo, Consolas, monospace;
}

html, body, [class*="css"] {
    font-family: var(--pp-font-sans);
    color: var(--pp-ink);
}

.block-container {
    padding-top: 1.75rem;
    padding-bottom: 1.5rem;
    max-width: 1180px;
}

/* Editorial serif page titles */
h1 {
    font-family: var(--pp-font-display) !important;
    font-weight: 400 !important;
    font-size: 2.85rem !important;
    line-height: 1.08 !important;
    letter-spacing: -0.025em !important;
    color: var(--pp-ink) !important;
}

h2, h3 {
    font-family: var(--pp-font-sans) !important;
    font-weight: 500 !important;
    letter-spacing: -0.01em !important;
    color: var(--pp-ink) !important;
}

/* Stat callouts use editorial serif */
div[data-testid="stMetric"] {
    background: var(--pp-cream-soft);
    border: 1px solid var(--pp-beige-deep);
    border-radius: 12px;
    padding: 16px 20px;
}

div[data-testid="stMetricValue"] {
    font-family: var(--pp-font-display) !important;
    font-weight: 400 !important;
    font-size: 2.4rem !important;
    line-height: 1.1 !important;
    color: var(--pp-ink) !important;
}

div[data-testid="stMetricLabel"] {
    font-family: var(--pp-font-sans) !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--pp-steel) !important;
}

/* Sober 8px button geometry (no pills) */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
    border-radius: 8px !important;
    font-family: var(--pp-font-sans) !important;
    font-weight: 500 !important;
    font-size: 0.875rem !important;
    padding: 0.55rem 1.2rem !important;
    transition: background-color 160ms ease, border-color 160ms ease;
}

.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background-color: var(--pp-orange) !important;
    border: 1px solid var(--pp-orange) !important;
    color: #FFFFFF !important;
}

.stButton > button[kind="primary"]:active,
.stFormSubmitButton > button[kind="primary"]:active {
    background-color: var(--pp-orange-deep) !important;
    border-color: var(--pp-orange-deep) !important;
}

.stButton > button[kind="secondary"],
.stDownloadButton > button {
    background-color: var(--pp-canvas) !important;
    border: 1px solid var(--pp-hairline-strong) !important;
    color: var(--pp-ink) !important;
}

/* Inputs and textareas */
.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"] > div {
    border-radius: 8px !important;
    border-color: var(--pp-hairline-strong) !important;
    background-color: var(--pp-canvas) !important;
}

/* Warm cream sidebar */
section[data-testid="stSidebar"] {
    background-color: var(--pp-cream) !important;
    border-right: 1px solid var(--pp-beige-deep);
}

/* Cards, expanders, and forms */
div[data-testid="stExpander"] {
    background-color: var(--pp-canvas);
    border: 1px solid var(--pp-hairline) !important;
    border-radius: 12px !important;
}

div[data-testid="stForm"] {
    background-color: var(--pp-cream-soft);
    border: 1px solid var(--pp-beige-deep) !important;
    border-radius: 12px !important;
    padding: 24px !important;
}

code, pre {
    font-family: var(--pp-font-mono) !important;
}

/* Atmospheric sunset hero banner */
.pp-hero {
    background: linear-gradient(
        135deg,
        #FFF6DC 0%,
        #FFD93D 38%,
        #F77F00 74%,
        #FA500F 100%
    );
    border: 1px solid var(--pp-beige-deep);
    border-radius: 12px;
    padding: 2.5rem 2.25rem;
    margin-bottom: 1.5rem;
}

.pp-hero-eyebrow {
    font-family: var(--pp-font-sans);
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--pp-ink);
    margin-bottom: 0.65rem;
}

.pp-hero-title {
    font-family: var(--pp-font-display);
    font-weight: 400;
    font-size: 3.4rem;
    line-height: 1.05;
    letter-spacing: -0.03em;
    color: var(--pp-ink);
    margin: 0 0 0.75rem 0;
}

.pp-hero-sub {
    font-family: var(--pp-font-sans);
    font-size: 1.05rem;
    line-height: 1.5;
    color: var(--pp-ink-soft);
    max-width: 680px;
    margin: 0;
}

/* Signature horizontal sunset stripe band */
.pp-sunset-stripe-wrap {
    margin-top: 2.75rem;
}

.pp-sunset-stripe {
    height: 18px;
    width: 100%;
    border-radius: 4px;
    background: linear-gradient(
        90deg,
        #FA500F 0%,
        #D9420A 20%,
        #F77F00 45%,
        #FDB813 70%,
        #FFD93D 86%,
        #FFF6DC 100%
    );
}

.pp-footer-note {
    font-family: var(--pp-font-sans);
    font-size: 0.78rem;
    color: var(--pp-steel);
    margin-top: 0.6rem;
    padding-bottom: 0.75rem;
}

@media (max-width: 768px) {
    .block-container {
        padding-left: 1rem;
        padding-right: 1rem;
        padding-top: 1rem;
    }
    h1 {
        font-size: 2.0rem !important;
    }
    .pp-hero {
        padding: 1.65rem 1.25rem;
    }
    .pp-hero-title {
        font-size: 2.25rem;
    }
}
</style>
"""


def apply_base_layout() -> None:
    """Apply the editorial sunset design system across the current page."""
    st.markdown(EDITORIAL_CSS, unsafe_allow_html=True)


def render_hero_banner(title: str, subtitle: str, eyebrow: str = "") -> None:
    """Render an atmospheric sunset-gradient hero panel."""
    eyebrow_html = f'<div class="pp-hero-eyebrow">{eyebrow}</div>' if eyebrow else ""
    st.markdown(
        f"""
        <div class="pp-hero">
            {eyebrow_html}
            <div class="pp-hero-title">{title}</div>
            <p class="pp-hero-sub">{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sunset_stripe(footer_text: str = "") -> None:
    """Render the signature horizontal sunset stripe band at the foot of the page."""
    note = footer_text or (
        "PYQPilot — Local-first B.Tech CSE study agent. "
        "Predictions are probabilities, not guarantees."
    )
    st.markdown(
        f"""
        <div class="pp-sunset-stripe-wrap">
            <div class="pp-sunset-stripe"></div>
            <div class="pp-footer-note">{note}</div>
        </div>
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

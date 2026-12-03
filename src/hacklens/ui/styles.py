"""Custom CSS design tokens and typography for HackLens AI."""

import streamlit as st

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');

:root {
    --hl-bg: #F7F6F2;
    --hl-surface: #FFFFFF;
    --hl-surface-muted: #EFECE6;
    --hl-border: #DDD9D0;
    --hl-ink: #18181B;
    --hl-ink-muted: #52525B;
    --hl-accent: #B45309;
    --hl-accent-soft: #FEF3C7;
    --hl-success: #15803D;
    --hl-success-soft: #DCFCE7;
    --hl-danger: #B91C1C;
    --hl-danger-soft: #FEE2E2;
    --hl-info: #1D4ED8;
    --hl-info-soft: #DBEAFE;
    --hl-radius: 6px;
}

html, body, [class*="css"] {
    font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    color: var(--hl-ink);
}

.stApp {
    background-color: var(--hl-bg);
}

code, pre, .hl-mono {
    font-family: 'IBM Plex Mono', monospace !important;
}

/* Tactile buttons */
.stButton > button {
    border-radius: var(--hl-radius);
    border: 1px solid var(--hl-border);
    font-weight: 500;
    transition: transform 80ms ease, box-shadow 120ms ease, border-color 120ms ease;
}

.stButton > button:hover {
    border-color: var(--hl-ink);
}

.stButton > button:active {
    transform: translateY(1px);
}

.stButton > button:focus-visible {
    outline: 2px solid var(--hl-accent);
    outline-offset: 2px;
}

/* Cards & Metrics */
.hl-card {
    background: var(--hl-surface);
    border: 1px solid var(--hl-border);
    border-radius: var(--hl-radius);
    padding: 1rem 1.15rem;
    margin-bottom: 0.75rem;
}

.hl-kpi-label {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--hl-ink-muted);
    margin-bottom: 0.25rem;
}

.hl-kpi-value {
    font-size: 1.75rem;
    font-weight: 700;
    font-family: 'IBM Plex Mono', monospace;
    color: var(--hl-ink);
    line-height: 1.15;
}

.hl-badge {
    display: inline-block;
    padding: 0.15rem 0.5rem;
    border-radius: 4px;
    font-size: 0.75rem;
    font-weight: 600;
    font-family: 'IBM Plex Mono', monospace;
}

.hl-badge-strong { background: var(--hl-success-soft); color: var(--hl-success); }
.hl-badge-promising { background: var(--hl-info-soft); color: var(--hl-info); }
.hl-badge-investigate { background: var(--hl-accent-soft); color: var(--hl-accent); }
.hl-badge-weak, .hl-badge-reject { background: var(--hl-danger-soft); color: var(--hl-danger); }
.hl-badge-neutral { background: var(--hl-surface-muted); color: var(--hl-ink-muted); }

.hl-header-bar {
    border-bottom: 1px solid var(--hl-border);
    padding-bottom: 0.75rem;
    margin-bottom: 1.25rem;
}
</style>
"""


def inject_styles() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

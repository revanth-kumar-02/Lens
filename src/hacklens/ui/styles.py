"""HackLens AI Editorial Design System — derived from Stitch project 4833387527553000598."""

import streamlit as st

STITCH_EDITORIAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Commissioner:wght@400;500;600;700&family=Crimson+Pro:ital,wght@0,400;0,500;0,600;0,700;1,400&family=Source+Code+Pro:wght@400;500;600&display=swap');

:root {
    --hl-primary: #A13A15;
    --hl-primary-hover: #C2522B;
    --hl-secondary: #88503D;
    --hl-bg: #FFF8F2;
    --hl-surface: #FFFFFF;
    --hl-surface-low: #FBF2E8;
    --hl-surface-container: #F5EDE3;
    --hl-surface-high: #EFE7DD;
    --hl-ink: #1F1B15;
    --hl-ink-variant: #57423B;
    --hl-outline: #635E56;
    --hl-border: #E2D9CE;
    --hl-success: #2E5A3E;
    --hl-success-bg: #E6F0E9;
    --hl-success-ink: #1B3B27;
    --hl-warning: #9A6315;
    --hl-warning-bg: #F9EFE0;
    --hl-warning-ink: #5C3907;
    --hl-error: #BA1A1A;
    --hl-error-bg: #FFDAD6;
    --hl-error-ink: #93000A;
    --hl-radius: 6px;
}

html, body, [class*="css"] {
    font-family: 'Commissioner', -apple-system, BlinkMacSystemFont, sans-serif;
    color: var(--hl-ink);
}

.stApp {
    background-color: var(--hl-bg);
}

/* Editorial Sidebar */
section[data-testid="stSidebar"] {
    background-color: var(--hl-surface-low);
    border-right: 1px solid var(--hl-border);
}

/* Serif Display & Headings */
h1, h2, .hl-serif {
    font-family: 'Crimson Pro', Georgia, serif !important;
    color: var(--hl-ink);
    letter-spacing: -0.02em;
}

h3, h4 {
    font-family: 'Commissioner', sans-serif !important;
    color: var(--hl-ink);
    font-weight: 600;
}

code, pre, .hl-mono {
    font-family: 'Source Code Pro', monospace !important;
}

/* Tactile Editorial Buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    border-radius: var(--hl-radius);
    border: 1px solid var(--hl-border);
    background-color: var(--hl-surface);
    color: var(--hl-ink);
    font-weight: 500;
    transition: background-color 120ms ease-out, border-color 120ms ease-out, transform 80ms ease-out;
}

.stButton > button:hover, .stDownloadButton > button:hover {
    border-color: var(--hl-primary);
    color: var(--hl-primary);
}

.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background-color: var(--hl-primary);
    border-color: var(--hl-primary);
    color: #FFFFFF;
}

.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
    background-color: var(--hl-primary-hover);
    border-color: var(--hl-primary-hover);
    color: #FFFFFF;
}

.stButton > button:active, .stFormSubmitButton > button:active {
    transform: translateY(1px);
}

.stButton > button:focus-visible, .stFormSubmitButton > button:focus-visible {
    outline: 2px solid var(--hl-primary);
    outline-offset: 2px;
}

/* Editorial Cards & KPIs */
.hl-header-bar {
    border-bottom: 1px solid var(--hl-border);
    padding-bottom: 1rem;
    margin-bottom: 1.5rem;
}

.hl-eyebrow {
    font-family: 'Source Code Pro', monospace;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--hl-primary);
    margin-bottom: 0.35rem;
}

.hl-display-title {
    font-family: 'Crimson Pro', Georgia, serif;
    font-size: 2.35rem;
    font-weight: 500;
    line-height: 1.1;
    letter-spacing: -0.02em;
    color: var(--hl-ink);
    margin: 0;
}

.hl-subtitle {
    margin: 0.4rem 0 0 0;
    color: var(--hl-ink-variant);
    font-size: 0.95rem;
    line-height: 1.45;
}

.hl-card {
    background: var(--hl-surface);
    border: 1px solid var(--hl-border);
    border-radius: var(--hl-radius);
    padding: 1.1rem 1.25rem;
    margin-bottom: 0.85rem;
}

.hl-kpi-label {
    font-family: 'Source Code Pro', monospace;
    font-size: 0.70rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--hl-outline);
    margin-bottom: 0.35rem;
}

.hl-kpi-value {
    font-family: 'Crimson Pro', Georgia, serif;
    font-size: 2.25rem;
    font-weight: 600;
    color: var(--hl-ink);
    line-height: 1.05;
}

.hl-kpi-foot {
    font-size: 0.78rem;
    color: var(--hl-ink-variant);
    margin-top: 0.35rem;
}

/* Semantic Status Pills */
.hl-badge {
    display: inline-block;
    padding: 0.18rem 0.55rem;
    border-radius: 4px;
    font-size: 0.72rem;
    font-weight: 600;
    font-family: 'Source Code Pro', monospace;
    letter-spacing: 0.03em;
}

.hl-badge-strong { background: var(--hl-success-bg); color: var(--hl-success-ink); border: 1px solid #C5DEC9; }
.hl-badge-promising { background: #E7EEF8; color: #1E3A5F; border: 1px solid #C7D7EE; }
.hl-badge-investigate { background: var(--hl-warning-bg); color: var(--hl-warning-ink); border: 1px solid #EBD7B8; }
.hl-badge-weak, .hl-badge-reject { background: var(--hl-error-bg); color: var(--hl-error-ink); border: 1px solid #F2B8B5; }
.hl-badge-neutral { background: var(--hl-surface-container); color: var(--hl-ink-variant); border: 1px solid var(--hl-border); }

/* Editorial Score Bar */
.hl-score-row {
    margin-bottom: 0.65rem;
}
.hl-score-meta {
    display: flex;
    justify-content: space-between;
    font-size: 0.84rem;
    margin-bottom: 0.25rem;
}
.hl-score-track {
    width: 100%;
    height: 6px;
    background: var(--hl-surface-container);
    border-radius: 3px;
    overflow: hidden;
}
.hl-score-fill {
    height: 100%;
    background: var(--hl-primary);
    border-radius: 3px;
}

/* Containers & Expanders */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: var(--hl-surface);
    border-color: var(--hl-border) !important;
    border-radius: var(--hl-radius) !important;
}
</style>
"""


def inject_styles() -> None:
    st.markdown(STITCH_EDITORIAL_CSS, unsafe_allow_html=True)

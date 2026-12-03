"""Reusable editorial UI components for HackLens AI."""

from __future__ import annotations

import html
import streamlit as st

from hacklens.models.domain import RecommendationCategory, VerificationStatus


def render_page_header(title: str, subtitle: str, eyebrow: str = "HACKLENS AI") -> None:
    st.markdown(
        f"""
        <div class="hl-header-bar">
            <div class="hl-eyebrow">{html.escape(eyebrow)}</div>
            <h1 class="hl-display-title">{html.escape(title)}</h1>
            <p class="hl-subtitle">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str | int, footnote: str = "") -> None:
    foot_html = f'<div class="hl-kpi-foot">{html.escape(footnote)}</div>' if footnote else ""
    st.markdown(
        f"""
        <div class="hl-card">
            <div class="hl-kpi-label">{html.escape(str(label))}</div>
            <div class="hl-kpi-value">{html.escape(str(value))}</div>
            {foot_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_score_bar(label: str, score: float, weight: int, note: str = "") -> None:
    pct = max(0, min(100, int((score / max(1, weight)) * 100)))
    st.markdown(
        f"""
        <div class="hl-score-row">
            <div class="hl-score-meta">
                <span><strong>{html.escape(label)}</strong></span>
                <span class="hl-mono">{score:.1f} / {weight}</span>
            </div>
            <div class="hl-score-track">
                <div class="hl-score-fill" style="width:{pct}%;"></div>
            </div>
            {f'<div style="font-size:0.78rem;color:#57423B;margin-top:0.2rem;">{html.escape(note)}</div>' if note else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def recommendation_badge(rec: RecommendationCategory) -> str:
    cls_map = {
        RecommendationCategory.STRONG_CANDIDATE: "hl-badge-strong",
        RecommendationCategory.PROMISING_CANDIDATE: "hl-badge-promising",
        RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION: "hl-badge-investigate",
        RecommendationCategory.WEAK_OPPORTUNITY: "hl-badge-weak",
        RecommendationCategory.NOT_RECOMMENDED: "hl-badge-reject",
    }
    cls = cls_map.get(rec, "hl-badge-neutral")
    return f'<span class="hl-badge {cls}">{html.escape(rec.value)}</span>'


def verification_badge(status: VerificationStatus) -> str:
    if status == VerificationStatus.OFFICIAL_VERIFIED:
        return '<span class="hl-badge hl-badge-strong">OFFICIAL SOURCE</span>'
    if status == VerificationStatus.SECONDARY_REFERENCE:
        return '<span class="hl-badge hl-badge-investigate">SECONDARY REF</span>'
    return '<span class="hl-badge hl-badge-neutral">UNVERIFIED</span>'

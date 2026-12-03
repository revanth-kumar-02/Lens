"""Reusable Streamlit UI components for HackLens AI."""

from __future__ import annotations

import html
import streamlit as st

from hacklens.models.domain import RecommendationCategory, VerificationStatus


def render_page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hl-header-bar">
            <h1 style="margin:0;font-size:1.65rem;font-weight:700;">{html.escape(title)}</h1>
            <p style="margin:0.25rem 0 0 0;color:#52525B;font-size:0.92rem;">{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str | int) -> None:
    st.markdown(
        f"""
        <div class="hl-card">
            <div class="hl-kpi-label">{html.escape(str(label))}</div>
            <div class="hl-kpi-value">{html.escape(str(value))}</div>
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

"""Indian hackathon source registry and provenance classification."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from hacklens.models.domain import SourceType, VerificationStatus


@dataclass(frozen=True)
class HackathonSource:
    source_id: str
    name: str
    category: str
    domains: tuple[str, ...]
    base_queries: tuple[str, ...]
    is_official: bool


HACKATHON_SOURCES: dict[str, HackathonSource] = {
    "sih": HackathonSource(
        source_id="sih",
        name="Smart India Hackathon (SIH)",
        category="Government / National",
        domains=("sih.gov.in", "mic.gov.in"),
        base_queries=(
            'site:sih.gov.in "problem statement"',
            '"Smart India Hackathon" "problem statement" ministry',
        ),
        is_official=True,
    ),
    "mygov": HackathonSource(
        source_id="mygov",
        name="MyGov & Government Innovation Challenges",
        category="Government Innovation",
        domains=("innovateindia.mygov.in", "mygov.in", "meity.gov.in", "dst.gov.in"),
        base_queries=(
            'site:innovateindia.mygov.in hackathon OR "innovation challenge"',
            'site:mygov.in "problem statement" challenge India',
        ),
        is_official=True,
    ),
    "iit_nit": HackathonSource(
        source_id="iit_nit",
        name="IIT & NIT Hackathons",
        category="University / Technical",
        domains=("ac.in", "edu.in", "unstop.com", "devfolio.co"),
        base_queries=(
            '"IIT" hackathon "problem statement" India',
            '"NIT" hackathon "problem statement" India',
        ),
        is_official=False,
    ),
    "unstop": HackathonSource(
        source_id="unstop",
        name="Unstop India Hackathons",
        category="Platform / Corporate & University",
        domains=("unstop.com",),
        base_queries=(
            'site:unstop.com/hackathons "problem statement" OR theme India',
            'site:unstop.com "innovation challenge" India',
        ),
        is_official=True,
    ),
    "devfolio": HackathonSource(
        source_id="devfolio",
        name="Devfolio India Hackathons",
        category="Platform / Builder & Startup",
        domains=("devfolio.co",),
        base_queries=(
            "site:devfolio.co hackathon India tracks",
            'site:devfolio.co "problem statement" OR "bounty"',
        ),
        is_official=True,
    ),
    "startup_corp": HackathonSource(
        source_id="startup_corp",
        name="Corporate & Startup Innovation Challenges",
        category="Corporate / Startup",
        domains=("startupindia.gov.in", "hackerearth.com", "nasscom.in"),
        base_queries=(
            'site:startupindia.gov.in "challenge" "problem statement"',
            'site:hackerearth.com/challenges/hackathon India "problem"',
        ),
        is_official=True,
    ),
}

OFFICIAL_DOMAINS = (
    "sih.gov.in",
    "mic.gov.in",
    "innovateindia.mygov.in",
    "mygov.in",
    "startupindia.gov.in",
    "meity.gov.in",
    "dst.gov.in",
    ".ac.in",
    ".gov.in",
    "unstop.com",
    "devfolio.co",
    "hackerearth.com",
)


def classify_source_provenance(url: str) -> tuple[bool, VerificationStatus]:
    """Determine if a URL is an official source vs secondary reference."""
    host = urlparse(url).netloc.lower()
    if any(dom in host for dom in OFFICIAL_DOMAINS):
        return True, VerificationStatus.OFFICIAL_VERIFIED
    if host:
        return False, VerificationStatus.SECONDARY_REFERENCE
    return False, VerificationStatus.UNVERIFIED


def classify_source_type(url: str) -> SourceType:
    """Map URL domain to an Evidence SourceType."""
    host = urlparse(url).netloc.lower()
    if any(d in host for d in ("sih.gov.in", "mygov.in", "gov.in", "unstop.com", "devfolio.co")):
        return SourceType.OFFICIAL_PORTAL
    if "github.com" in host or "gitlab.com" in host or "huggingface.co" in host:
        return SourceType.OPEN_SOURCE_REPO
    if any(d in host for d in ("arxiv.org", "ieee.org", "acm.org", "scholar.google", "sciencedirect", "springer")):
        return SourceType.ACADEMIC_PAPER
    if "patents.google.com" in host or "ipindia" in host:
        return SourceType.PATENT
    if "devpost.com" in host or "ethglobal" in host:
        return SourceType.PREVIOUS_HACKATHON
    if host:
        return SourceType.NEWS_OR_BLOG
    return SourceType.UNKNOWN

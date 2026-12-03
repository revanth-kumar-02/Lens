"""Indian hackathon source registry and provenance classification."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from hacklens.models.domain import SourceType, VerificationStatus


DISCOVERY_STRATEGIES: tuple[str, ...] = (
    "competition_problem_statements",
    "real_world_problem_discovery",
    "academic_research_discovery",
    "existing_product_solution_discovery",
    "open_source_implementation_discovery",
    "previous_hackathon_challenge_discovery",
)

STRATEGY_EXPECTED_CATEGORIES: dict[str, tuple[str, ...]] = {
    "competition_problem_statements": ("competition_problem_statement",),
    "real_world_problem_discovery": ("real_world_opportunity", "supporting_research_evidence"),
    "academic_research_discovery": ("supporting_research_evidence",),
    "existing_product_solution_discovery": ("supporting_research_evidence", "real_world_opportunity"),
    "open_source_implementation_discovery": ("supporting_research_evidence",),
    "previous_hackathon_challenge_discovery": ("competition_problem_statement", "supporting_research_evidence"),
}


@dataclass(frozen=True)
class HackathonSource:
    source_id: str
    name: str
    category: str
    domains: tuple[str, ...]
    base_queries: tuple[str, ...]
    is_official: bool
    supported_strategies: tuple[str, ...] = ()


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
        supported_strategies=(
            "competition_problem_statements",
            "previous_hackathon_challenge_discovery",
        ),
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
        supported_strategies=(
            "competition_problem_statements",
            "real_world_problem_discovery",
        ),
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
        supported_strategies=(
            "competition_problem_statements",
            "previous_hackathon_challenge_discovery",
        ),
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
        supported_strategies=(
            "competition_problem_statements",
            "previous_hackathon_challenge_discovery",
        ),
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
        supported_strategies=(
            "competition_problem_statements",
            "previous_hackathon_challenge_discovery",
        ),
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
        supported_strategies=(
            "competition_problem_statements",
            "existing_product_solution_discovery",
            "real_world_problem_discovery",
        ),
    ),
    "web_research": HackathonSource(
        source_id="web_research",
        name="Real-World Industry & Public-Sector Research",
        category="Real-World Context / Industry",
        domains=(),
        base_queries=("real-world industry challenge AI deployment",),
        is_official=False,
        supported_strategies=(
            "real_world_problem_discovery",
            "existing_product_solution_discovery",
        ),
    ),
    "academic_research": HackathonSource(
        source_id="academic_research",
        name="Academic & Technical Research Literature",
        category="Academic / Research",
        domains=("arxiv.org", "ieee.org", "acm.org"),
        base_queries=("site:arxiv.org",),
        is_official=False,
        supported_strategies=("academic_research_discovery",),
    ),
    "github_oss": HackathonSource(
        source_id="github_oss",
        name="Open-Source Repositories & Reference Implementations",
        category="Open Source / GitHub",
        domains=("github.com",),
        base_queries=("site:github.com",),
        is_official=False,
        supported_strategies=("open_source_implementation_discovery",),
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

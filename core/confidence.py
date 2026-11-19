"""Data quality and confidence scoring framework.

Every response from Fleet should communicate not just WHAT we found, but
HOW CONFIDENT we are in it. This is what separates a commodity data feed
from an intelligence service.

Confidence is computed from:
1. Source authority (government DB > API > scraped)
2. Source count (found in 3/5 sources > found in 1/5)
3. Data freshness (updated today > updated last month)
4. Cross-source agreement (all sources agree > sources conflict)

The score is 0.0-1.0 and included in every response as `meta.confidence`.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class SourceAuthority(Enum):
    """How authoritative is this data source?"""
    OFFICIAL_DB = 1.0       # Our own DB (NPPES, OFAC, SEC, NE Provenance)
    GOVERNMENT_API = 0.95   # Live government API (SEC EDGAR, Weather.gov)
    REGULATED_EXCHANGE = 0.9  # Coinbase, Kraken (regulated entities)
    AGGREGATOR_API = 0.7    # CoinGecko, Open-Meteo (aggregators)
    PUBLIC_REGISTRY = 0.8   # State SOS (Socrata), OpenCorporates
    NEWS_RSS = 0.5          # Google News, GDELT
    UNOFFICIAL_API = 0.4    # Yahoo Finance (unofficial)
    UNKNOWN = 0.3


@dataclass
class SourceEvidence:
    """Evidence from a single data source."""
    source_name: str
    authority: SourceAuthority
    found: bool
    value: any = None
    freshness_hours: float = 0  # How old is this data?

    @property
    def authority_score(self) -> float:
        return self.authority.value if self.found else 0.0


def compute_confidence(evidence: list[SourceEvidence]) -> dict:
    """Compute a confidence score from multiple source evidence.

    Returns a dict with the score and reasoning, suitable for
    inclusion in API responses.
    """
    if not evidence:
        return {"score": 0.0, "level": "none", "reason": "no sources queried"}

    found_sources = [e for e in evidence if e.found]

    if not found_sources:
        return {
            "score": 0.0,
            "level": "none",
            "sources_queried": len(evidence),
            "sources_found": 0,
            "reason": "not found in any source",
        }

    # Factor 1: Source authority (weighted average of found sources)
    authority_score = sum(e.authority_score for e in found_sources) / len(found_sources)

    # Factor 2: Source coverage (found in N of M sources)
    coverage_score = len(found_sources) / len(evidence)

    # Factor 3: Freshness (penalize stale data)
    freshness_scores = []
    for e in found_sources:
        if e.freshness_hours <= 1:
            freshness_scores.append(1.0)
        elif e.freshness_hours <= 24:
            freshness_scores.append(0.9)
        elif e.freshness_hours <= 168:  # 1 week
            freshness_scores.append(0.7)
        elif e.freshness_hours <= 720:  # 30 days
            freshness_scores.append(0.5)
        else:
            freshness_scores.append(0.3)
    freshness_score = sum(freshness_scores) / len(freshness_scores) if freshness_scores else 0.5

    # Weighted combination
    score = (
        authority_score * 0.4 +
        coverage_score * 0.35 +
        freshness_score * 0.25
    )

    # Determine level
    if score >= 0.85:
        level = "high"
    elif score >= 0.6:
        level = "medium"
    elif score >= 0.3:
        level = "low"
    else:
        level = "very_low"

    return {
        "score": round(score, 3),
        "level": level,
        "sources_queried": len(evidence),
        "sources_found": len(found_sources),
        "authority_score": round(authority_score, 3),
        "coverage_score": round(coverage_score, 3),
        "freshness_score": round(freshness_score, 3),
        "sources": [
            {
                "name": e.source_name,
                "found": e.found,
                "authority": e.authority.name.lower(),
            }
            for e in evidence
        ],
    }

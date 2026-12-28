"""Name matching for screening (OFAC, LEIE).

The database (pg_trgm) only proposes candidates. Every candidate is then
scored here on the words that identify it: legal-form words (CORP, LLC,
LTD...) and filler words do not count, so "Microsoft Corporation" does not
match "RIF CORPORATION". Word order does not matter ("Vladimir Putin" matches
"PUTIN, Vladimir Vladimirovich"), and small spelling differences still score
high ("Vladmir Putin").

score() is 0..1.
- At or above POTENTIAL_MATCH: a potential match that needs review (flags).
- WEAK_MATCH up to POTENTIAL_MATCH: reported as a weak match, does not flag.
  A one-word query that is half of a two-word listed name lands here
  ("Apple Inc" vs "ORIENTAL APPLE COMPANY", "Smith" vs "JUDITH A SMITH").
- Below WEAK_MATCH: not reported.
"""

import re
from difflib import SequenceMatcher

POTENTIAL_MATCH = 0.86
WEAK_MATCH = 0.8

# Words that say what kind of organization it is, not which one.
_LEGAL = {
    "INC", "INCORPORATED", "LLC", "LLP", "LP", "LTD", "LIMITED", "CORP", "CORPORATION", "CO",
    "COMPANY", "PLC", "SA", "AG", "GMBH", "BV", "NV", "SRL", "SPA", "SAS", "OOO", "OAO", "ZAO",
    "PAO", "AO", "PJSC", "JSC", "OJSC", "CJSC", "TOO", "PTE", "PTY", "FZE", "FZCO", "FZC", "LLC.",
    "GROUP", "HOLDING", "HOLDINGS", "THE", "AND", "OF", "DE", "DEL", "LA", "EL", "AL", "DA", "DO",
    "DOS", "DAS", "DI", "DU", "LE", "VAN", "VON", "Y", "E", "ET", "MD", "DDS", "DO.", "PC", "PA",
    "PLLC", "DBA", "AKA", "FKA", "MR", "MRS", "MS", "DR",
}
# Common business words: they count, but only a little.
_GENERIC = {
    "BANK", "TRADING", "TRADE", "INTERNATIONAL", "INDUSTRIES", "INDUSTRY", "INDUSTRIAL",
    "SERVICES", "SERVICE", "GLOBAL", "ENTERPRISES", "ENTERPRISE", "INVESTMENT", "INVESTMENTS",
    "FOUNDATION", "GENERAL", "NATIONAL", "COMMERCIAL", "SHIPPING", "LOGISTICS", "TECHNOLOGY",
    "TECHNOLOGIES", "SOLUTIONS", "MANAGEMENT", "CONSULTING", "PARTNERS", "ASSOCIATES", "CENTER",
    "CENTRE", "MEDICAL", "HEALTH", "HEALTHCARE", "PHARMACY", "CLINIC", "CARE", "HOME", "FAMILY",
    "GROUP", "IMPORT", "EXPORT", "MARINE", "OIL", "GAS", "ENERGY", "PETROLEUM", "COMPANY",
    "ORGANIZATION", "ASSOCIATION", "INSTITUTE", "UNIVERSITY", "MINISTRY", "AGENCY", "FUND",
    "CAPITAL", "FINANCIAL", "FINANCE", "EXCHANGE", "UNITED", "NEW", "FIRST", "AMERICAN",
}
_GENERIC_WEIGHT = 0.25
_WORD_MATCH = 0.8


def tokens(name: str) -> list[str]:
    s = re.sub(r"[^0-9A-Z]+", " ", (name or "").upper())
    return [t for t in s.split() if t and t not in _LEGAL and not (len(t) == 1 and not t.isdigit())]


def _weight(t: str) -> float:
    return _GENERIC_WEIGHT if t in _GENERIC else 1.0


def _sim(a: str, b: str) -> float:
    if a == b:
        return 1.0
    # A lone initial matches a word that starts with it, weakly.
    if len(a) == 1 or len(b) == 1:
        return 0.6 if a[0] == b[0] else 0.0
    r = SequenceMatcher(None, a, b).ratio()
    # Below this, two words are different words (MARY vs GARY), not a misspelling.
    return r if r >= _WORD_MATCH else 0.0


def _coverage(src: list[str], dst: list[str]) -> float:
    if not src:
        return 0.0
    total = sum(_weight(t) for t in src)
    got = sum(_weight(t) * max((_sim(t, d) for d in dst), default=0.0) for t in src)
    return got / total


def score(query: str, candidate: str) -> float:
    """How well `candidate` matches `query`, 0..1, ignoring word order and legal forms."""
    q, c = tokens(query), tokens(candidate)
    if not q or not c:
        return 0.0
    if sorted(q) == sorted(c):
        return 1.0
    return round(0.7 * _coverage(q, c) + 0.3 * _coverage(c, q), 3)


def is_exact(query: str, candidate: str) -> bool:
    return bool(tokens(query)) and sorted(tokens(query)) == sorted(tokens(candidate))


# Words that mark an organization's name (moved here from the NY loader, Dec 27, 2026, so the
# state loaders and the subject=organization filter share one copy).
ORG_WORDS = re.compile(
    r"&|\b(INC|INCORPORATED|LLC|L\.L\.C|LLP|LTD|CORP|CORPORATION|CO|COMPANY|P\.?C|PLLC|PSC|"
    r"GROUP|PHARMACY|PHCY|DRUGS?|APOTHECARY|CENTERS?|CENTRE|CNTR|SERVICES?|CLINICS?|HOSPITAL|"
    r"HEALTH|HEALTHCARE|MEDICAL|DENTAL|SUPPLY|SUPPLIES|SUPPLIER|EQUIPMENT|TRANSPORTATION|TRANS|"
    r"TRANSPORT|AMBULANCE|AMBULETTE|MEDICAR|MEDICAB|LAB|LABS|LABORATORY|LABORATORIES|"
    r"DIAGNOSTICS?|ASSOCIATES|ASSOC|CARE|HOMES?|AGENCY|ENTERPRISES?|ENT|SOLUTIONS|MANAGEMENT|"
    r"FOUNDATION|INSTITUTE|PHYSICIANS|PHARMACEUTICALS?|NURSING|REHAB|REHABILITATION|THERAPY|"
    r"SYSTEMS|DME|RX|CAB|TAXI|LIVERY|TRAVEL|SCHOOL|ACADEMY|COUNSELING|MARKETING|TRUST|PARTNERS|"
    r"OPTICAL|VISION|IMAGING|NETWORK|LIVING|RESIDENTIAL|WELLNESS|BILLING|CONSULTING|SURGICAL|"
    r"ORTHOTICS|MOBILITY|PROVIDERS|PRACTICE|SHOP|STORE|MART|DELIVERY)\b", re.I)


def looks_like_organization(name: str) -> bool:
    return bool(ORG_WORDS.search((name or "").upper()))

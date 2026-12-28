"""LangChain tool definitions for the Provenance Data Grid API."""

from __future__ import annotations

import os
from typing import Any, Optional, Type

import httpx
from langchain_core.callbacks import (
    AsyncCallbackManagerForToolRun,
    CallbackManagerForToolRun,
)
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

DEFAULT_BASE_URL = "https://pdg.neprovenance.com"
DEFAULT_TIMEOUT = 30


class PDGClient:
    """Shared HTTP client for Provenance Data Grid API calls."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self.base_url = (base_url or os.getenv("PDG_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        self.api_key = api_key or os.getenv("PDG_API_KEY", "")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def get(self, path: str, params: Optional[dict] = None) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{self.base_url}{path}",
                params=params,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def aget(self, path: str, params: Optional[dict] = None) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}{path}",
                params=params,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------


class SanctionsScreenInput(BaseModel):
    name: str = Field(description="Name to screen against US and UK sanctions lists")
    subject: str = Field(default="organization", description=(
        "organization or person. A person needs a paid PDG API key, purpose and certify_not_fcra=True; not for "
        "employment, credit, insurance, housing or licensing decisions (see https://pdg.neprovenance.com/terms)"))
    purpose: Optional[str] = Field(default=None, description="When subject is person: sanctions_export_compliance or research")
    certify_not_fcra: bool = Field(default=False, description="When subject is person: must be True")


class EntitySearchInput(BaseModel):
    name: str = Field(description="Business name to search")
    state: Optional[str] = Field(default=None, description="Two-letter US state code (optional)")


class ProviderSearchInput(BaseModel):
    name: Optional[str] = Field(default=None, description="Provider or organization name")
    npi: Optional[str] = Field(default=None, description="NPI number for exact lookup")
    state: Optional[str] = Field(default=None, description="Two-letter US state code")
    city: Optional[str] = Field(default=None, description="City name")
    taxonomy: Optional[str] = Field(default=None, description="Taxonomy/specialty code")
    limit: int = Field(default=10, description="Max results (1-50)")


class CompanyFinancialsInput(BaseModel):
    cik: str = Field(description="SEC CIK number (e.g. 320193 for Apple)")


class CryptoPriceInput(BaseModel):
    symbol: str = Field(description="Cryptocurrency symbol (e.g. btc, eth, sol)")


class WebExtractInput(BaseModel):
    url: str = Field(description="URL to extract content from")


class WebSearchInput(BaseModel):
    query: str = Field(description="Search query")


class WeatherInput(BaseModel):
    lat: float = Field(description="Latitude")
    lon: float = Field(description="Longitude")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


def _format(data: dict[str, Any]) -> str:
    """Return the 'data' field from a PDG envelope, or the full response as str."""
    import json

    payload = data.get("data", data)
    return json.dumps(payload, indent=2, default=str)


class PDGSanctionsScreen(BaseTool):
    """Screen a name against US sanctions and export lists (OFAC SDN and Consolidated, BIS, State) and the UK Sanctions List, aliases included.

    Returns exact and fuzzy matches. Use for sanctions checks before payments
    and for vendor due diligence. subject is "organization" by default; screening
    a person needs a paid API key, a purpose and certify_not_fcra=True.
    """

    name: str = "pdg_sanctions_screen"
    description: str = (
        "Screen a person or entity name against US sanctions and export lists (OFAC SDN and Consolidated, BIS, State) and the UK Sanctions List, aliases included. "
        "Returns fuzzy matches with similarity scores. Use for sanctions compliance and vendor due diligence. "
        "Not for employment, credit, insurance, housing or licensing decisions about a person (FCRA)."
    )
    args_schema: Type[BaseModel] = SanctionsScreenInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    @staticmethod
    def _params(name, subject, purpose, certify_not_fcra):
        p = {"name": name, "subject": subject}
        if subject == "person":
            p.update({"purpose": purpose or "", "certify_not_fcra": str(bool(certify_not_fcra)).lower()})
        return p

    def _run(
        self,
        name: str,
        subject: str = "organization",
        purpose: Optional[str] = None,
        certify_not_fcra: bool = False,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get("/sanctions/screen", self._params(name, subject, purpose, certify_not_fcra)))

    async def _arun(
        self,
        name: str,
        subject: str = "organization",
        purpose: Optional[str] = None,
        certify_not_fcra: bool = False,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget("/sanctions/screen", self._params(name, subject, purpose, certify_not_fcra)))


class PDGEntitySearch(BaseTool):
    """Search for business entities across SEC EDGAR, NPPES (9.89M providers),
    and state Secretary of State databases (NY, PA, CT, CO, OR).
    """

    name: str = "pdg_entity_search"
    description: str = (
        "Search for a business entity by name across SEC, NPPES, and state SOS databases. "
        "Optionally filter by US state code. Returns registrations, CIK, NPI, and filings."
    )
    args_schema: Type[BaseModel] = EntitySearchInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        name: str,
        state: Optional[str] = None,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        params: dict[str, Any] = {"name": name}
        if state:
            params["state"] = state
        return _format(self.client.get("/entity/search", params))

    async def _arun(
        self,
        name: str,
        state: Optional[str] = None,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        params: dict[str, Any] = {"name": name}
        if state:
            params["state"] = state
        return _format(await self.client.aget("/entity/search", params))


class PDGProviderSearch(BaseTool):
    """Search 9.89M US healthcare providers by name, NPI, location, or specialty."""

    name: str = "pdg_provider_search"
    description: str = (
        "Search US healthcare providers (9.89M records). Query by name, NPI number, "
        "city, state, ZIP, or taxonomy/specialty code. Returns provider details and addresses."
    )
    args_schema: Type[BaseModel] = ProviderSearchInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        name: Optional[str] = None,
        npi: Optional[str] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        taxonomy: Optional[str] = None,
        limit: int = 10,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        params = {k: v for k, v in {"name": name, "npi": npi, "state": state, "city": city, "taxonomy": taxonomy, "limit": limit}.items() if v is not None}
        return _format(self.client.get("/provider/search", params))

    async def _arun(
        self,
        name: Optional[str] = None,
        npi: Optional[str] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        taxonomy: Optional[str] = None,
        limit: int = 10,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        params = {k: v for k, v in {"name": name, "npi": npi, "state": state, "city": city, "taxonomy": taxonomy, "limit": limit}.items() if v is not None}
        return _format(await self.client.aget("/provider/search", params))


class PDGCompanyFinancials(BaseTool):
    """Get SEC financial data for a public company: revenue, net income, assets, EPS."""

    name: str = "pdg_company_financials"
    description: str = (
        "Get key financial data for a SEC-registered public company by CIK number. "
        "Returns revenue, net income, total assets, liabilities, equity, cash, debt, "
        "shares outstanding, and EPS from XBRL filings."
    )
    args_schema: Type[BaseModel] = CompanyFinancialsInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        cik: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get(f"/company/{cik}/financials"))

    async def _arun(
        self,
        cik: str,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget(f"/company/{cik}/financials"))


class PDGCryptoPrice(BaseTool):
    """Get current cryptocurrency price, 24h change, volume, and market cap."""

    name: str = "pdg_crypto_price"
    description: str = (
        "Get the current USD price, 24-hour change, trading volume, and market cap "
        "for a cryptocurrency. Supports BTC, ETH, SOL, and 100+ coins."
    )
    args_schema: Type[BaseModel] = CryptoPriceInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        symbol: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get(f"/price/crypto/{symbol.lower()}"))

    async def _arun(
        self,
        symbol: str,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget(f"/price/crypto/{symbol.lower()}"))


class PDGWebExtract(BaseTool):
    """Extract a web page's main content as clean, LLM-ready markdown."""

    name: str = "pdg_web_extract"
    description: str = (
        "Fetch a URL and extract its main content as clean markdown. "
        "Strips ads, navigation, scripts, and formatting noise. "
        "Same algorithm as Firefox Reader View."
    )
    args_schema: Type[BaseModel] = WebExtractInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        url: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get("/web/extract", {"url": url}))

    async def _arun(
        self,
        url: str,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget("/web/extract", {"url": url}))


class PDGWebSearch(BaseTool):
    """Search the web and return structured results with titles, URLs, and descriptions."""

    name: str = "pdg_web_search"
    description: str = (
        "Search the web via Brave Search. Returns structured results with "
        "titles, URLs, and descriptions. Use for real-time information retrieval."
    )
    args_schema: Type[BaseModel] = WebSearchInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        query: str,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get("/web/search", {"q": query}))

    async def _arun(
        self,
        query: str,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget("/web/search", {"q": query}))


class PDGWeather(BaseTool):
    """Get current weather conditions and 48-hour forecast for any coordinates."""

    name: str = "pdg_weather"
    description: str = (
        "Get current weather conditions and a 48-hour forecast for a location "
        "specified by latitude and longitude coordinates."
    )
    args_schema: Type[BaseModel] = WeatherInput
    client: PDGClient = Field(default_factory=PDGClient)

    model_config = {"arbitrary_types_allowed": True}

    def _run(
        self,
        lat: float,
        lon: float,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        return _format(self.client.get(f"/weather/{lat},{lon}"))

    async def _arun(
        self,
        lat: float,
        lon: float,
        run_manager: Optional[AsyncCallbackManagerForToolRun] = None,
    ) -> str:
        return _format(await self.client.aget(f"/weather/{lat},{lon}"))


# ---------------------------------------------------------------------------
# Convenience: get all tools at once
# ---------------------------------------------------------------------------

ALL_TOOLS = [
    PDGSanctionsScreen,
    PDGEntitySearch,
    PDGProviderSearch,
    PDGCompanyFinancials,
    PDGCryptoPrice,
    PDGWebExtract,
    PDGWebSearch,
    PDGWeather,
]


def get_pdg_tools(
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> list[BaseTool]:
    """Return instances of all PDG tools sharing a single client config.

    Args:
        api_key: PDG API key. Falls back to PDG_API_KEY env var.
        base_url: Override the default API base URL.

    Returns:
        List of LangChain tool instances ready for use with an agent.
    """
    client = PDGClient(api_key=api_key, base_url=base_url)
    return [cls(client=client) for cls in ALL_TOOLS]

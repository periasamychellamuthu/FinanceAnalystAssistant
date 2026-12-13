"""Financial Modeling Prep ticker resolver."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx

from config.settings import settings

from .base import TickerResolution, TickerResolver, TickerResolverError


class FmpTickerResolver(TickerResolver):
    name = "fmp"
    base_url = "https://financialmodelingprep.com"

    async def resolve(self, company_name: str) -> TickerResolution:
        query = urlencode({"query": company_name, "limit": 1, "apikey": settings.financial_modeling_prep_api_key})
        url = f"{self.base_url}/api/v3/search-name?{query}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url)

        if response.status_code >= 400:
            raise TickerResolverError(f"FMP ticker lookup failed with HTTP {response.status_code}.")

        payload = response.json()
        if not isinstance(payload, list) or not payload:
            raise TickerResolverError(f"Could not resolve ticker for company: {company_name}")

        first = payload[0]
        symbol = first.get("symbol")
        if not symbol:
            raise TickerResolverError(f"FMP ticker lookup did not return a symbol for: {company_name}")

        return TickerResolution(
            ticker=str(symbol).upper(),
            company_name=first.get("name") or company_name,
            source=self.name,
        )

"""PostgreSQL-backed cache for ticker lookups.

This module intentionally stores only company-name to ticker mappings. News,
sentiment, and agent outputs are not cached here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from config.settings import settings
from database.postgres_pool import PostgresPoolStore

_SCHEMA_SQL = Path(__file__).with_name("ticker_store.sql").read_text(encoding="utf-8")


@dataclass(frozen=True)
class TickerCacheRecord:
    ticker: str
    company_name: str | None
    source: str
    resolved_at: datetime
    expires_at: datetime


class TickerCacheUnavailable(RuntimeError):
    """Raised when the ticker cache cannot be used safely."""


class TickerLookupCache(Protocol):
    async def get(self, company_name: str) -> TickerCacheRecord | None:
        raise NotImplementedError

    async def store(
        self,
        *,
        company_name: str,
        ticker: str,
        resolved_company_name: str | None,
        source: str,
    ) -> TickerCacheRecord:
        raise NotImplementedError


class PostgresTickerLookupCache(PostgresPoolStore):
    """Small PostgreSQL cache scoped to ticker resolution only."""

    schema_sql = _SCHEMA_SQL
    unavailable_error = TickerCacheUnavailable
    store_label = "Ticker lookup cache"
    autocommit = True

    def __init__(self) -> None:
        super().__init__()
        self.ttl_seconds = settings.ticker_lookup_cache_ttl_seconds
        self.now_fn = lambda: datetime.now(timezone.utc)

    async def get(self, company_name: str) -> TickerCacheRecord | None:
        await self.initialize()

        normalized_company_name = normalize_company_name(company_name)
        now = self.now_fn()

        try:
            async with self._connection() as conn:
                dict_row = self._dict_row_factory()
                async with conn.cursor(row_factory=dict_row) as cursor:
                    await cursor.execute(
                        """
                        SELECT ticker, company_name, source, resolved_at, expires_at
                        FROM ticker_lookup_cache
                        WHERE normalized_company_name = %s
                          AND expires_at > %s
                        """,
                        (normalized_company_name, now),
                    )
                    row = await cursor.fetchone()
        except TickerCacheUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            raise TickerCacheUnavailable(f"Ticker lookup cache is unavailable: {exc}") from exc

        if row is None:
            return None
        return TickerCacheRecord(
            ticker=str(row["ticker"]).upper(),
            company_name=row["company_name"],
            source=str(row["source"]),
            resolved_at=row["resolved_at"],
            expires_at=row["expires_at"],
        )

    async def store(
        self,
        *,
        company_name: str,
        ticker: str,
        resolved_company_name: str | None,
        source: str,
    ) -> TickerCacheRecord:
        await self.initialize()

        normalized_company_name = normalize_company_name(company_name)
        resolved_at = self.now_fn()
        expires_at = resolved_at + timedelta(seconds=self.ttl_seconds)

        try:
            async with self._connection() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(
                        """
                        INSERT INTO ticker_lookup_cache (
                            normalized_company_name,
                            ticker,
                            company_name,
                            source,
                            resolved_at,
                            expires_at,
                            updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (normalized_company_name)
                        DO UPDATE SET
                            ticker = EXCLUDED.ticker,
                            company_name = EXCLUDED.company_name,
                            source = EXCLUDED.source,
                            resolved_at = EXCLUDED.resolved_at,
                            expires_at = EXCLUDED.expires_at,
                            updated_at = EXCLUDED.updated_at
                        """,
                        (
                            normalized_company_name,
                            ticker.upper(),
                            resolved_company_name,
                            source,
                            resolved_at,
                            expires_at,
                            resolved_at,
                        ),
                    )
        except TickerCacheUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            raise TickerCacheUnavailable(f"Ticker lookup cache is unavailable: {exc}") from exc

        return TickerCacheRecord(
            ticker=ticker.upper(),
            company_name=resolved_company_name,
            source=source,
            resolved_at=resolved_at,
            expires_at=expires_at,
        )

    @staticmethod
    def _dict_row_factory():
        try:
            from psycopg.rows import dict_row
        except ImportError as exc:  # pragma: no cover - dependency/configuration issue
            raise TickerCacheUnavailable("psycopg row factories are required for ticker lookup caching.") from exc
        return dict_row


def normalize_company_name(company_name: str) -> str:
    return " ".join(company_name.strip().casefold().split())


_default_ticker_lookup_cache = PostgresTickerLookupCache()


def get_ticker_lookup_cache() -> PostgresTickerLookupCache:
    return _default_ticker_lookup_cache


async def initialize_ticker_lookup_cache() -> None:
    await _default_ticker_lookup_cache.initialize()


async def close_ticker_lookup_cache() -> None:
    await _default_ticker_lookup_cache.close()

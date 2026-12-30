"""Shared app-lifetime PostgreSQL connection pool lifecycle for database stores."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator, ClassVar

from config.settings import settings


class PostgresPoolStore:
    """Base class owning pool open/close, one-time schema setup, and connection access.

    Subclasses set `schema_sql`, `unavailable_error`, and `store_label`.
    """

    schema_sql: ClassVar[str]
    unavailable_error: ClassVar[type[RuntimeError]]
    store_label: ClassVar[str]
    autocommit: ClassVar[bool] = False

    def __init__(self) -> None:
        self.database_url = settings.database_url
        self.min_pool_size = settings.postgres_pool_min_size
        self.max_pool_size = settings.postgres_pool_max_size
        self._pool = None
        self._initialized = False

    async def initialize(self) -> None:
        """Open the connection pool and initialize the schema once."""

        if self._initialized:
            return
        if not self.database_url:
            raise self.unavailable_error(f"DATABASE_URL is not configured for {self.store_label}.")

        try:
            from psycopg_pool import AsyncConnectionPool
        except ImportError as exc:  # pragma: no cover - dependency/configuration issue
            raise self.unavailable_error(f"psycopg_pool is required for {self.store_label}.") from exc

        try:
            #AsyncConnectionPool is not an async operation
            pool = AsyncConnectionPool(
                self.database_url,
                min_size=self.min_pool_size,
                max_size=self.max_pool_size,
                kwargs={"autocommit": self.autocommit},
                open=False,
            )
            await pool.open()
            await pool.wait()
            self._pool = pool
            async with self._connection() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(self.schema_sql)
                if not self.autocommit:
                    await conn.commit()
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            await self.close()
            raise self._wrap_error(exc) from exc

        self._initialized = True

    async def close(self) -> None:
        """Close the app-lifetime PostgreSQL connection pool."""

        pool = self._pool
        self._pool = None
        self._initialized = False
        if pool is not None:
            await pool.close()

    def _wrap_error(self, exc: Exception) -> RuntimeError:
        if isinstance(exc, self.unavailable_error):
            return exc
        return self.unavailable_error(f"{self.store_label} is unavailable: {exc}")

    @asynccontextmanager
    async def _connection(self) -> AsyncGenerator[object, None]:
        if self._pool is None:
            raise self.unavailable_error(f"{self.store_label} has not been initialized.")
        async with self._pool.connection() as conn:
            yield conn

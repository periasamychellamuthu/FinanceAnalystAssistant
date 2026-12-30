"""PostgreSQL persistence for Rebalancing Assistant source-of-truth baselines."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Protocol

from database.postgres_pool import PostgresPoolStore

_SCHEMA_SQL = Path(__file__).with_name("rebalancing_persistence.sql").read_text(encoding="utf-8")


class RebalancingPersistenceUnavailable(RuntimeError):
    """Raised when rebalancing persistence cannot be used safely."""


class RebalancingPersistenceStore(Protocol):
    async def save_accepted_baseline(
        self,
        *,
        client_id: str,
        portfolio_name: str,
        baseline_snapshot: Mapping[str, Any],
        assumptions: list[str],
        warnings: list[str],
    ) -> None:
        raise NotImplementedError

    async def load_latest_baseline(self, *, client_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    async def load_draft(self, *, client_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    async def save_draft(
        self,
        *,
        client_id: str,
        draft_snapshot: Mapping[str, Any],
        analysis_snapshot: Mapping[str, Any] | None = None,
    ) -> None:
        raise NotImplementedError

    async def load_draft_analysis(self, *, client_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    async def delete_draft(self, *, client_id: str) -> None:
        raise NotImplementedError


class PostgresRebalancingPersistenceStore(PostgresPoolStore):
    """Stores Current Investment (accepted baseline) and Planned Investment (draft) per static client."""

    schema_sql = _SCHEMA_SQL
    unavailable_error = RebalancingPersistenceUnavailable
    store_label = "Rebalancing Assistant persistence"

    async def save_accepted_baseline(
        self,
        *,
        client_id: str,
        portfolio_name: str,
        baseline_snapshot: Mapping[str, Any],
        assumptions: list[str],
        warnings: list[str],
    ) -> None:
        await self.initialize()

        try:
            from psycopg.types.json import Jsonb
        except ImportError as exc:  # pragma: no cover - dependency/configuration issue
            raise RebalancingPersistenceUnavailable(
                "psycopg JSON helpers are required for Rebalancing Assistant persistence."
            ) from exc

        event_snapshot = {
            "baseline": baseline_snapshot,
            "assumptions": assumptions,
            "warnings": warnings,
        }

        try:
            async with self._connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cursor:
                        await cursor.execute(
                            """
                            INSERT INTO rebalancing_client_baselines (
                                client_id,
                                portfolio_name,
                                baseline_snapshot,
                                assumptions_snapshot,
                                warnings_snapshot,
                                accepted_at,
                                updated_at
                            ) VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
                            ON CONFLICT (client_id)
                            DO UPDATE SET
                                portfolio_name = EXCLUDED.portfolio_name,
                                baseline_snapshot = EXCLUDED.baseline_snapshot,
                                assumptions_snapshot = EXCLUDED.assumptions_snapshot,
                                warnings_snapshot = EXCLUDED.warnings_snapshot,
                                updated_at = EXCLUDED.updated_at
                            """,
                            (
                                client_id,
                                portfolio_name,
                                Jsonb(dict(baseline_snapshot)),
                                Jsonb(assumptions),
                                Jsonb(warnings),
                            ),
                        )
                        await cursor.execute(
                            """
                            INSERT INTO rebalancing_audit_events (
                                client_id,
                                event_type,
                                request_id,
                                event_snapshot
                            ) VALUES (%s, %s, %s, %s)
                            """,
                            (
                                client_id,
                                "baseline_accepted",
                                "N/A",
                                Jsonb(event_snapshot),
                            ),
                        )
                        # Saving Current Investment always clears the Planned Investment draft.
                        await cursor.execute(
                            "DELETE FROM rebalancing_client_drafts WHERE client_id = %s",
                            (client_id,),
                        )
        except RebalancingPersistenceUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            raise RebalancingPersistenceUnavailable(
                f"Rebalancing Assistant persistence is unavailable: {exc}"
            ) from exc

    async def load_latest_baseline(self, *, client_id: str) -> dict[str, Any] | None:
        return await self._fetch_snapshot(
            "SELECT baseline_snapshot FROM rebalancing_client_baselines WHERE client_id = %s",
            client_id,
        )

    async def load_draft(self, *, client_id: str) -> dict[str, Any] | None:
        return await self._fetch_snapshot(
            "SELECT draft_snapshot FROM rebalancing_client_drafts WHERE client_id = %s",
            client_id,
        )

    async def save_draft(
        self,
        *,
        client_id: str,
        draft_snapshot: Mapping[str, Any],
        analysis_snapshot: Mapping[str, Any] | None = None,
    ) -> None:
        """Save the draft together with its latest analysis (a new draft always replaces the old analysis)."""
        from psycopg.types.json import Jsonb

        await self._execute(
            """
            INSERT INTO rebalancing_client_drafts (client_id, draft_snapshot, latest_analysis, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (client_id)
            DO UPDATE SET
                draft_snapshot = EXCLUDED.draft_snapshot,
                latest_analysis = EXCLUDED.latest_analysis,
                updated_at = EXCLUDED.updated_at
            """,
            (
                client_id,
                Jsonb(dict(draft_snapshot)),
                Jsonb(dict(analysis_snapshot)) if analysis_snapshot is not None else None,
            ),
        )

    async def load_draft_analysis(self, *, client_id: str) -> dict[str, Any] | None:
        return await self._fetch_snapshot(
            "SELECT latest_analysis FROM rebalancing_client_drafts WHERE client_id = %s",
            client_id,
        )

    async def delete_draft(self, *, client_id: str) -> None:
        await self._execute("DELETE FROM rebalancing_client_drafts WHERE client_id = %s", (client_id,))

    async def _fetch_snapshot(self, sql: str, client_id: str) -> dict[str, Any] | None:
        await self.initialize()
        try:
            async with self._connection() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (client_id,))
                    row = await cursor.fetchone()
        except RebalancingPersistenceUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            raise RebalancingPersistenceUnavailable(
                f"Rebalancing Assistant persistence is unavailable: {exc}"
            ) from exc

        if row is None:
            return None
        snapshot = row[0]
        return dict(snapshot) if isinstance(snapshot, Mapping) else snapshot

    async def _execute(self, sql: str, params: tuple) -> None:
        await self.initialize()
        try:
            async with self._connection() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cursor:
                        await cursor.execute(sql, params)
        except RebalancingPersistenceUnavailable:
            raise
        except Exception as exc:  # pragma: no cover - depends on local PostgreSQL availability
            raise RebalancingPersistenceUnavailable(
                f"Rebalancing Assistant persistence is unavailable: {exc}"
            ) from exc


_default_rebalancing_store = PostgresRebalancingPersistenceStore()


def get_rebalancing_persistence_store() -> PostgresRebalancingPersistenceStore:
    return _default_rebalancing_store


async def close_rebalancing_persistence_store() -> None:
    await _default_rebalancing_store.close()

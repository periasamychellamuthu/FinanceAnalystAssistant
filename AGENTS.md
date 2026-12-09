# FinanceHelpDesk — Agent Instructions

## Directory Architecture (Strict Boundaries)
- `server/` — All business logic, domain services, request validation, and HTTP API routes. Never put business rules only in `web/`.
- `web/` — Frontend client UI, views, state management, and API client calls.
- `database/` — Database connection setup, SQL/ORM migrations, schema definitions, and seed scripts.
- `config/` — Centralized environment variable parsing, validation, and runtime configuration.
- `utils/` — Pure, stateless shared utilities (e.g., integer-cent money math, UTC date formatting, shared types).

## Tech Stack & Commands
- **Stack:** [Fill in once chosen during Slice 1 grilling, e.g., TypeScript / React / Fastify / PostgreSQL]
- **Install:** `npm install`
- **Dev Server:** `npm run dev`
- **Tests:** `npm test`

## Skills & Source of Truth
- Project skills live locally in `.agents/skills/` (`domain-modeling`, `grill-with-docs`, `grilling`, `grill-me`, `research`).
- `GRILL.md` is the single source of truth for all agreed product decisions, financial domain rules, schemas, and edge cases.
- Read `GRILL.md` from disk before starting any new slice or modifying existing business logic.

## Engineering & Domain Guardrails
1. **Domain Modeling First:** Use `domain-modeling` for financial entities (tickets, approvals, transactions, audit logs) and enforce strict invariants (e.g., store money as integer minor units/cents, enforce role-based access in `server/`).
2. **Grill Before Coding:** Before implementing any new feature, run `grill-with-docs` (ask at most 2 rounds of questions), write all agreed decisions and a Mermaid diagram into `GRILL.md`, and propose small vertical slices across `database/`, `server/`, and `web/`. Wait for explicit user approval before writing feature code.
3. **Single-Folder Incremental Delivery:** Build all slices incrementally inside these directories. Never duplicate project folders. Run tests and verify behavior after every slice before moving on.
4. **Keep Specs Synced:** Whenever a requirement changes mid-build, update `GRILL.md` first, then update code and tests.

# BlueKnight Collaborative Reports API

REST API that turns read-only market research reports into collaborative documents with optimistic concurrency, append-only audit log, and an LLM rewrite stub.

---

## Quick start

```bash
# 1. Python environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Copy env vars
cp .env.example .env            # edit JWT_SECRET at minimum

# 3. Start databases
docker-compose up -d db         # port 5432 (dev)
docker-compose up -d db_test    # port 5433 (tests)

# 4. Migrate + seed
alembic upgrade head
python -m scripts.seed

# 5. Run
uvicorn app.main:app --reload --port 8000

# 6. Test
pytest -v

# 7. Lint
ruff check app/ tests/
```

---

## Schema overview

| Table | Purpose |
|-------|---------|
| `users` | Accounts — each has an `org_id` (integer, no separate org table) |
| `market_research_reports` | Source documents — owns a `sections` JSONB blob |
| `report_sections` | One row per section key per report; tracks `version` and `content` independently |
| `report_section_edits` | Append-only audit log; every write creates one row with before/after content |
| `report_shares` | Active grants giving `view` or `edit` access to non-owner users within the same org |

The migration (`alembic/versions/0001_collaborative_reports.py`) creates the three new tables plus two Postgres enum types (`edit_source`, `share_permission`) and backfills `report_sections` from the existing JSONB blob via `INSERT … ON CONFLICT DO NOTHING`.

---

## Design notes

### Auth

JWT (HS256) tokens carry `{ user_id, org_id }`. The `get_current_user` dependency decodes the Bearer token; the `get_report_access` dependency resolves the caller's role (owner / editor / viewer) in a single LEFT JOIN query. Roles determine which endpoints are accessible:

- Owner-only: share CRUD (endpoints 1–3)
- Owner or editor: write endpoints (PATCH, revert, AI rewrite)
- Any access: read endpoints (GET report, GET section, history)

Cross-organisation sharing is rejected at the service layer before the insert.

### Concurrency (optimistic locking)

Section writes use a single CTE round-trip that atomically updates the row and inserts the audit entry:

```sql
WITH updated AS (
  UPDATE report_sections
  SET content = $1, version = version + 1, …
  WHERE report_id = $2 AND section_key = $3 AND version = $4   -- ← lock predicate
  RETURNING …
),
logged AS (
  INSERT INTO report_section_edits … SELECT … FROM updated
)
SELECT * FROM updated;
```

Zero rows returned means the version didn't match — the caller gets 412. Because the UPDATE and INSERT share the same CTE, the audit entry is only written on a successful version match; a failed lock attempt produces no DB rows at all.

The `ETag` response header carries the current version as a quoted integer (`"3"`). Clients send it back as `If-Match` on writes. Missing `If-Match` → 400.

### Audit log

`report_section_edits` is append-only; no row is ever mutated or deleted. Every write path (human edit, revert, AI rewrite) uses the same `write_section_cte` function with a different `source` enum value. Reverts write a *new* edit row whose `content_after` equals the target edit's `content_before` — the original edit rows are left untouched.

History is paginated via an opaque base64 cursor encoding `<iso-timestamp>:<id>`, ordered `ts DESC, id DESC`.

---

## Assumptions

The spec left several details unspecified; these were the choices made:

1. **Python 3.11+** — `slots=True` on dataclasses requires 3.10; 3.11 is stable (tested on 3.13)
2. **FastAPI** — async-native, matches async LLMClient Protocol
3. **SQLAlchemy 2.0 async** — allows raw SQL CTE via `text()` while keeping ORM models
4. **Cursor format** — opaque base64 string encoding `<ts_iso8601>:<id>`
5. **Full content in GET /reports/{id}** — sections array includes content field
6. **Revert 409** — edit_id belongs to a different (report_id, section_key) pair
7. **docker-compose** — `db` (5432 dev) and `db_test` (5433 tests)
8. **Per-test isolation** — `session.commit = session.flush` + rollback on teardown; `NullPool` on test engine
9. **JWT payload** — `{ "user_id": int, "org_id": int }` (no `exp` enforced in dev)
10. **LLM messages** — system "You are a market research editor." + user message with instruction + JSON content
11. **ETag format** — RFC 7232 quoted integer e.g. `"3"`
12. **Error body** — `{ "detail": "string" }` (FastAPI default)
13. **list_shares** — returns only active shares (revoked_at IS NULL)
14. **org_id** — plain integer on users, no separate organisations table

---

## What's intentionally out of scope

- Real LLM provider (OpenAI, Anthropic, etc.) — `InMemoryLLMClient` uppercases content
- JWT issuance / signup flows — tokens are minted by the test helper only
- Real-time push / WebSockets / SSE
- OT/CRDT conflict resolution
- Cross-organisation sharing
- Rich-text rendering
- Generating new reports from scratch

## What I'd do next

- Wire a real `LLMClient` implementation (e.g. `AnthropicLLMClient`) behind the `LLMClient` Protocol; the rest of the code needs no changes
- Add `exp` enforcement and a `/auth/token` endpoint
- Add rate-limiting on write endpoints
- Add `report_id` ownership cache to avoid the access-check query on every request
- Explore using PostgreSQL advisory locks for strict serialisable writes on hot sections

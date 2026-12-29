# CompatOps

Enterprise hardware and software compatibility management system.

## Current milestone

Backend foundation and PostgreSQL data model (14 core entities), with service-layer rules
for compatibility evaluation, catalogue revisions, memberships and audit events. No API
endpoints beyond `/health` yet. See `docs/FINAL_CORRECTION_PASS.md`.

## Stack

- FastAPI + Python
- PostgreSQL 16
- SQLAlchemy 2.x
- Alembic
- Pytest
- React + TypeScript (frontend scaffold comes in a later milestone)

## Setup

Requirements: Python 3.12+, Docker with Compose v2. Run from the repository root.

```bash
cp .env.example .env        # change the password in POSTGRES_PASSWORD and both URLs
docker compose up -d --wait db

cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -c constraints.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Health endpoint: http://localhost:8000/health

`DATABASE_URL` is read from the environment, falling back to the root `.env` file.
`POSTGRES_PASSWORD` only takes effect when the data volume is first created.

## Migrations

Run from `backend/`.

```bash
alembic current                       # applied revision
alembic check                         # fails if models and schema differ
alembic upgrade head --sql            # print SQL without connecting
alembic revision --autogenerate -m "describe the change"   # review the result by hand
alembic downgrade -1                  # destructive: drops data
```

Autogenerate does not reliably detect changes to CHECK constraints or expression indexes.
Write those by hand.

## Tests

Tests use a separate database whose schema is **dropped and rebuilt** on every run.

```bash
# from the repository root, once
docker compose exec db createdb -U compatops compatops_test

cd backend
export TEST_DATABASE_URL=postgresql+psycopg://compatops:change-me-local@localhost:5432/compatops_test
pytest
```

`TEST_DATABASE_URL` must be exported in the shell (it is not read from `.env`).
Without it, the PostgreSQL tests are skipped.

The suite refuses to wipe a database unless its name ends in `_test`, the URL has no query
parameter redirecting the connection, it differs from `DATABASE_URL`, and the server confirms
the name. Non-local hosts also need `ALLOW_REMOTE_TEST_DATABASE=1`.

## Important design notes

- Organization ownership is represented explicitly and tenant consistency is reinforced with composite foreign keys.
- Authorization must still scope every query by the authenticated user's organization membership.
- Published and retired revisions are immutable; `services/catalogue.py` copies them to a new DRAFT.
- Compatibility checks preserve device and requirement snapshots for historical accuracy.
- The last-admin rule is enforced in `services/membership.py`; all membership changes must use it.
- Services flush but do not commit. The caller owns the transaction.
- Requirement severity has no default, and RECOMMENDED requirements are always ADVISORY.
- Audit actors are checked against membership when an event is written, not by a foreign key.
- Requirement values are validated by `schemas/catalogue.py`; formats are in `services/evaluation_rules.py`.
- Audit logs are append-only by application policy in this MVP.
- Organizations are deactivated with `is_active`; hard deletion is blocked once they own devices,
  products or audit history.
- Compatibility checks and their items cannot be removed by cascading deletes.
- Users with memberships cannot be hard-deleted; remove memberships through the service first.
- `updated_at` is maintained by SQLAlchemy, not by a database trigger.

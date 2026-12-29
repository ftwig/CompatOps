# Final correction pass (revision 0002)

## Status at a glance

| Level | What it covers |
|-------|----------------|
| Implemented | All corrections, except the audit composite foreign key (deliberately omitted) |
| Executed and passed | 8 pure-Python tests (evaluation rules, test-database guard) |
| Static checks passed | Compilation, internal imports, line length, model/migration constraint match |
| **NOT RUN** | PostgreSQL tests, existing test suite, every Alembic command |

The code has never run against a database or with SQLAlchemy installed. Treat it as unverified
until the commands under "To verify" succeed.

## Original compared with the scaffold

The scaffold's author states that it was written without the original files.

| Area | Original | Scaffold | Decision |
|------|----------|----------|----------|
| Tables | 14 | Redefines 7 and adds 2 replacements | Kept the original 14 |
| Check history | `compatibility_checks`, `compatibility_check_items` | `compatibility_snapshots` | Rejected |
| Audit | `audit_logs` | `audit_events` | Rejected |
| Vocabulary columns | Strings with CHECKs | PostgreSQL enums | Rejected |
| Components | RAM, CPU_CORES, CPU_ARCHITECTURE, GPU, STORAGE | CPU, MEMORY, STORAGE, OS, GPU | Kept original |
| Requirement value | `expected_value` | `value_json` | Kept original |
| Versions | `product_id`, `version_number`, `revision` | `version_tag`, `revision_number`, no product | Kept original |
| Tenant keys | Composite foreign keys | Single-column, many cascading | Kept original |
| Parent revision | `0001` | `0001_initial_schema` (does not exist) | Uses `0001` |
| `uq_memberships_org_user` | Already exists | Created again, dropped on downgrade | Not touched |
| Evaluator | None | Always `compatible: True` | Rejected; rules implemented |
| Revision copy | None | Omits product and supported operating systems | Rewritten |
| Last admin | None | Removal only, not demotion | Both covered |

Kept from the scaffold, as ideas: the CHECK expression for severity, the unique key columns,
the nullable storage columns and locking the organization row.

## A gap in the brief

The brief refers to existing compatibility and catalogue services, application schemas and API
endpoints. The original has none: only models, one migration, database settings and `/health`.
The services and schemas here are therefore **new**, built on the existing models. No endpoints
were added, because that would need authentication.

## Files

Added:

| File | Purpose |
|------|---------|
| `backend/alembic/versions/0002_final_correction_pass.py` | Migration |
| `backend/app/services/__init__.py`, `errors.py` | Package and domain errors |
| `backend/app/services/evaluation_rules.py` | Pure compatibility rules and value formats |
| `backend/app/services/compatibility.py` | Eligibility checks, snapshots, check items |
| `backend/app/services/catalogue.py` | Draft revisions and revision changes |
| `backend/app/services/membership.py` | Role change and removal with last-admin lock |
| `backend/app/services/audit.py` | Audit writes with actor membership check |
| `backend/app/schemas/__init__.py`, `catalogue.py`, `device.py` | Input validation |
| `backend/tests/db_guard.py`, `test_db_guard.py` | Test database safety |
| `backend/tests/test_evaluation_rules.py` | Rule tests (no database) |
| `backend/tests/test_final_correction_pass.py` | Database and service tests |
| `docs/FINAL_CORRECTION_PASS.md` | This report |

Modified:

| File | Change |
|------|--------|
| `backend/app/models/entities.py` | Storage columns and CHECKs; severity CHECK; unique key; no severity default |
| `backend/tests/conftest.py` | Stronger wipe guard |
| `backend/tests/factories.py` | Passes `severity` explicitly |
| `backend/tests/test_constraints.py` | Passes `severity` explicitly in two tests |
| `backend/tests/test_migrations.py` | Adds an upgrade-from-0001 test with data |
| `backend/requirements.txt` | Lists `pydantic`, now imported directly (already pinned) |
| `README.md`, `REVIEW.md` | Updated to match |

No files, tests, endpoints or constraints were removed. The only schema item removed is the
severity server default. `0001_initial_schema.py` is unchanged.

## Migration review

- `0002` has `down_revision = "0001"`, the only earlier revision, so there is one head.
- Adds two nullable columns. Existing devices get NULL and satisfy all three CHECKs.
- Total storage must be positive. Available storage may be 0, because a full disk is real.
- Drops the severity default, then adds the CHECK and the unique constraint. None of the new
  names appears in `0001`.
- Before changing anything, it counts contradictory and duplicate requirement rows and stops if
  there are any. It does not rewrite them, since they may belong to published revisions. In
  offline SQL mode this count is skipped and the constraints themselves fail instead.
- Downgrade restores the default and drops the constraints and columns. Storage values are lost.

### Why there is no audit foreign key

A key from `audit_logs (organization_id, actor_user_id)` to `memberships` does not fit history:

| `ON DELETE` | Effect |
|-------------|--------|
| RESTRICT | A member who has any audit event can never be removed |
| SET NULL (actor) | Removing a member erases who performed past actions |
| CASCADE | Removing a member deletes history |

Membership is checked when the event is written. If the database must enforce it too, a
`BEFORE INSERT` trigger would do so without affecting history. It is not included.

## Behaviour chosen here (please confirm)

- Value formats: `{"mb": n}` (RAM, STORAGE), `{"cores": n}`, `{"architectures": [...]}`,
  `{"models": [...]}` (GPU). Unrecognised stored values evaluate as UNKNOWN.
- STORAGE compares available space. If it is unknown, a total that is too small still fails.
- GPU never fails: an unlisted model is UNKNOWN, because names cannot be ranked.
- An operating system with no support statement is UNKNOWN, not FAIL.
- Overall: any FAIL gives INCOMPATIBLE; otherwise a mandatory UNKNOWN gives INDETERMINATE;
  otherwise an unmet advisory minimum or LIMITED OS gives CONDITIONALLY_COMPATIBLE.
  An unmet recommendation alone stays COMPATIBLE.
- RETIRED revisions are as immutable as published ones and can also be copied to a draft.
- Copied evidence keeps `verified_at`, which is cleared if the statement it supports changes.

## Test report

Executed here (Python 3.12.3):

| Command | Result |
|---------|--------|
| `python3 -m compileall -q app alembic tests` | Succeeded |
| Temporary script calling each test in `test_db_guard.py` and `test_evaluation_rules.py` (not Pytest) | 8 passed, 0 failed |
| Temporary AST script: imports, line length, constraint comparison | Passed after fixing one unused import and one long line |

Not executed, because PostgreSQL, Docker, SQLAlchemy, Alembic, Pydantic and Pytest were not
available and there was no network: `alembic upgrade head`, `alembic downgrade -1`,
`alembic check`, `pytest -v`, Ruff.

### To verify

From `backend/`, after the README setup, against disposable databases
(`downgrade` drops data):

```bash
alembic upgrade head
alembic downgrade -1
alembic upgrade head
alembic check
pytest -v        # with TEST_DATABASE_URL set; confirm nothing is skipped
```

## Unresolved issues

1. Database behaviour is unverified, including the two-session last-admin tests.
2. No authentication or role authorization. Services trust `organization_id` and
   `actor_user_id` from the caller; `actor_user_id=None` means a system event.
3. Eligibility, immutability, last-admin and audit rules live in services. Direct ORM or SQL
   writes bypass them.
4. The last-admin rule counts memberships, not whether those users are active.
5. There are no publish, retire, device or product services. `DeviceStorage` is not yet used by
   a write path. A future publish or retire operation must lock the version row.
6. The test guard refuses to run if `DATABASE_URL` and `TEST_DATABASE_URL` name the same
   database, which some CI setups do.

# Database foundation: review and verification report

## Problems found in the original

| # | Severity | Problem | Evidence |
|---|----------|---------|----------|
| 1 | Critical | `.gitignore` excluded `alembic/versions/*`, so migrations would never be committed | File inspection |
| 2 | Critical | Deleting an organization cascaded to its audit logs and catalogue | Reproduced |
| 3 | Critical | Deleting a product destroyed PUBLISHED versions | Reproduced |
| 4 | High | A refresh session could be "replaced by" another user's session | Reproduced |
| 5 | High | Deleting a user cascaded memberships, bypassing the last-admin rule | FK definition |
| 6 | Medium | Explicit `None` in `old_values`/`new_values` stored JSON `null`, not SQL `NULL` | Reproduced |
| 7 | Medium | `compatibility_check_items.component` had no CHECK | File inspection |
| 8 | Medium | `actual_value` was NOT NULL, forcing a placeholder for unknown values | File inspection |
| 9 | Medium | Several FK columns had no supporting index | File inspection |
| 10 | Medium | No Alembic setup, settings module or session module | File inspection |
| 11 | Medium | Compose published port 5432 on all interfaces with a default password | File inspection |
| 12 | Low | `SQLAlchemy<3.0` installed 2.1, although the spec says 2.0 | Observed |
| 13 | Low | `ix_software_products_org_id` duplicated the leading column of another index | File inspection |

The composite tenant foreign keys, `LOWER()` unique indexes, partial hostname index and
evidence XOR constraint in the original were correct and are kept.

## Corrections

- **Delete rules.** Organization → devices, products, audit logs: RESTRICT. Product → versions,
  check → items, checks → device/version, device/OS support → operating system: RESTRICT.
  User → memberships: RESTRICT. Draft content (version → requirements, OS support → evidence)
  still cascades, as do organization → memberships and user → refresh sessions.
  Audit actor stays SET NULL.
- **Refresh sessions.** Composite self-FK on `(replaced_by_session_id, user_id, family_id)`,
  `ON DELETE SET NULL (replaced_by_session_id)` (PostgreSQL 15+), and no self-replacement.
- **Check items.** New CHECKs for component, for pairing `OPERATING_SYSTEM` with `OS_SUPPORT`,
  and `actual_value` required unless the result is UNKNOWN or NOT_APPLICABLE.
  `OPERATING_SYSTEM` is a new vocabulary value: please confirm it.
- **JSONB.** `none_as_null=True` on nullable columns.
- **Indexes.** Added for device OS, supported OS, both evidence targets, check software version,
  audit actor and session replacement. Removed the redundant product index.
- **Infrastructure.** Alembic, `app/core/config.py`, `app/db/session.py`, constraint naming
  convention, `constraints.txt`, SQLAlchemy pinned below 2.1.
- **Compose.** Password required, port bound to 127.0.0.1, health check over TCP.
- **Housekeeping.** Fixed `.gitignore`, reformatted with Ruff, updated README and `.env.example`.

## Recommendation: `requirement_type` and `severity` (not applied)

`RECOMMENDED` + `MANDATORY` is contradictory: a recommendation that fails the check is a minimum.
`MINIMUM` + `ADVISORY` can be valid, for example a minimum for an optional feature.
The `MANDATORY` default also makes a RECOMMENDED row mandatory when severity is omitted.

Proposed rule: `CHECK (requirement_type <> 'RECOMMENDED' OR severity = 'ADVISORY')`,
and drop the server default.

Migration implications: before any data exists this is trivial. Later, first update violating
rows (published revisions are meant to be immutable, so decide whether to issue new revisions),
then add the constraint `NOT VALID` and `VALIDATE` it. Past check snapshots must not be rewritten.

## Verification

Environment: Python 3.12.3, PostgreSQL 16.16 (Ubuntu package, **not** the Docker image).

| Item | Result |
|------|--------|
| Tables migrated | 14 (plus `alembic_version`) |
| Primary keys | 14 |
| Foreign keys | 18, of which 9 composite |
| Unique constraints | 12, of which 11 multi-column |
| Other indexes | 23, of which 3 unique (all `LOWER()`), 1 of those partial |
| CHECK constraints | 23 |
| Migration on PostgreSQL | Succeeded, online and from offline SQL |
| Downgrade then upgrade | Succeeded |
| `alembic check` | No differences (it does not compare CHECK constraints) |
| Tests | 35 passed, 0 failed, 0 skipped |
| Tests without a database | 2 passed, 33 skipped |

**Not verified:** `docker compose up`. The `postgres:16` image could not be pulled here.
`docker compose config` parsed the file and rejected a missing password. Container start,
health check, volume persistence and the `createdb` command in the README were not run.
A fresh database was built from a clean copy with the README's Python commands against a local
PostgreSQL server, so the full Docker-based path is **not yet proven**.

## Remaining risks and decisions

- Last-admin protection is not implemented. The service should lock the organization row
  (`SELECT ... FOR UPDATE`) before counting admins.
- Immutability of published revisions, check history and audit logs is application policy only.
  The database still allows UPDATE. Triggers or restricted grants would enforce it.
- The Compose user is a superuser. Production needs a least-privilege application role.
- `devices` has no storage column, so STORAGE requirements can only evaluate as UNKNOWN.
- Duplicate requirements (same version, component and type) are allowed. Decide whether
  GPU or STORAGE need several rows before adding a unique constraint.
- Component-specific Pydantic validation of JSONB values is not written yet.
- `audit_logs.actor_user_id` and `entity_id` are not tenant-checked by the database.
- Check items do not store severity; it has to be kept in `requirements_snapshot`.
- Nothing prevents a new check against a soft-deleted device or a DRAFT version.

## Update: revision 0002

The report above describes revision 0001. Its `requirement_type`/`severity` recommendation and
several remaining risks are addressed in `docs/FINAL_CORRECTION_PASS.md`. The test results above
are from 0001 and have **not** been repeated for 0002.

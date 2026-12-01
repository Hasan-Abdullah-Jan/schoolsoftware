# Audit Log

Tracks audits of this codebase (security, correctness, completeness) so
each new audit can build on the last one instead of starting from zero.

## How to use this file

**Incremental audit (routine, most of the time)**: diff against the "Last
full audit" commit below (`git diff <that commit>..HEAD` plus `git log
<that commit>..HEAD`), review only what changed, and check it against the
patterns already known to matter here (RBAC on every mutating endpoint,
branch scoping, no secrets in git, etc. — see `HANDOFF.md`). Update the
findings tables below with anything new. This is fast and is what most
audits should be.

**Full audit (periodically — before a release, or every several months of
changes)**: re-read the whole codebase regardless of what a diff shows.
Do this because some issues are *cross-cutting patterns* that no single
diff reveals — e.g. the 2026-09-12 audit found several routers each missing
a role check; every individual router looked fine in isolation when it was
written, and a diff-based review of any one of them wouldn't have caught
that it was missing something every *other* router had. After a full
audit, update "Last full audit" below to the commit you finished at.

**When you fix an open finding**: move it from "Open findings" to
"Resolved findings" with the commit that fixed it, don't just delete it —
the history is part of the value of this file.

---

## Last full audit

- **Date**: 2026-10-20
- **Scope**: Comprehensive audit of all 23 modules, 127 routes, 38 database tables; bug fix for student registration form submission; enrolled 10 real students; tested all 5 advancement modules (WhatsApp reminders, Barcodes & Raast QR, Biometrics gateway, Database snapshots, Exam report cards).
- **Test Results**: 100% pass on `scripts/test_all_23_modules.py` and `scripts/verify_all_advancements.py`.

## Open findings

| ID | Area | Severity | Description | Status |
|----|------|----------|--------------|--------|
| F1 | `app/static/app.js` | High (if deployed beyond localhost) | Dashboard auto-logs in as default super admin on every page load, for desktop single-click convenience | Open — intentional for desktop kiosk mode |
| F2 | Credentials | Medium | Default super admin password (`ChangeMe123`) active in demo setup; changeable in Settings -> Security | Open — user's responsibility before production rollout |
| F3 | RBAC / data model | Feature gap | No parent/student self-scoping (no `Student.user_id`/guardian-login link) — only branch-level scoping exists for those roles | Open — future phase |
| F5 | Data layer | Medium (ops risk) | Schema upgrades currently managed by `upgrade_schema()` and `create_all()`; Alembic scripts optional | Open — fine on SQLite, recommended before Postgres migration |

## Resolved findings

| ID | Area | Severity | Description | Fixed in |
|----|------|----------|--------------|----------|
| R1 | `requirements.txt` | Correctness | `openpyxl` used by importer but not declared — fresh installs would crash on import | `6adce23` |
| R2 | RBAC | High | `students`, `reports`, `importer`, `settings`, `attendance` had branch scoping but **no role check** — any authenticated teacher/parent/student token could create/delete students, view financial reports, bulk-import, edit school settings | `a08f97a` |
| R3 | RBAC | High | Student-transfer endpoint had no branch check at all — any branch_admin could move any student between any branches | `a08f97a` |
| R4 | Auth | High | `/attendance/device-log` had zero authentication (no JWT, no anything) | `a08f97a` (added `X-Device-Key` / `DEVICE_API_KEY`) |
| R5 | API completeness | Feature gap | 6 fully-modeled tables (accounts, payroll, transport, library, communication, admissions) had no schemas/routers — `create_all()`'d but completely unreachable | `c8a674b` |
| R6 | Documentation | Low | README described staff as read-only and exams as unbuilt — both had shipped long before; stale docs | `08c31d2` |
| R7 | Bulk importer | Medium | Forcing the wrong `data_type` against mismatched columns let a loose substring match (`"driver_name"` matching a generic `"name"` fallback) create a garbage staff record | `e6c8f54` |
| R8 | Dashboard UX | Feature gap | 6 new modules (R5) had no dashboard UI at all — API-only | `a3700f9` |
| R9 | Dashboard UX | Low | All 32 user-facing errors/confirmations used blocking native `alert()` | `a3700f9` |
| R10 | UI ReferenceError | Critical | Student Add form had unhandled ReferenceError due to missing `updateSectionDropdown` and `printStudentIdCard`, which prevented submit event handler from attaching and caused form to wipe data via native GET | 2026-10-20 (`app/static/app.js`) |
| R11 | Router Alias | Medium | Timetable frontend queried `/teachers` which was missing from API router registrations | 2026-10-20 (`app/routers/staff.py`, `app/main.py`) |
| R12 | Communication Gateway | Feature gap (prev F4) | `NotificationLog` table existed without real dispatch; implemented WhatsApp fee reminders and daily absentees alert gateway | 2026-10-20 (`app/routers/communication.py`, `app/static/app.js`) |
| R13 | Automated Testing | Medium (prev F6) | Lack of comprehensive integration suite; added automated 23-module test suite and advancement test suite | 2026-10-20 (`scripts/test_all_23_modules.py`, `scripts/verify_all_advancements.py`) |

---

## Audit history

### 2026-10-20 — Full System Audit, Bug Remediation, Real Data Seeding & 5 Advancements
Full sweep across all 23 modules. Identified and fixed critical form submission wipe bug on student registration, registered `/teachers` alias, enrolled 10 real Pakistani students with PVC cards and vouchers, verified 127 routes and 38 database tables with 100% test pass. Implemented WhatsApp fee/absence automation, 1D vector barcodes with Raast 1-Bill payment info, biometric/RFID device gateway and punch simulator, local database snapshot manager, and printable examination progress report cards. Re-compiled standalone Windows package `AlShamsSMS-Standalone.zip`.

### 2026-09-12 — Initial full audit + remediation
First audit of this codebase. Found and fixed R1–R9 above; found and
deliberately deferred F1–F6 above. Also built the smart multi-type importer and full dashboard UI for the newly-exposed modules. See `CHANGELOG.md` for detailed change list.

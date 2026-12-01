# Project Handoff — AlShams School Management System

Written 2026-09-12. Read this first if you (or a future session) are picking
this project up cold. It's the "what's actually true right now" doc;
`README.md` is the user-facing setup/feature doc, `CHANGELOG.md` is the
dated history, and `AUDIT_LOG.md` tracks security/quality audits so they
don't restart from zero each time — this one is the orientation + priorities
doc.

## What this is

A single-codebase, multi-branch School Management System for a Pakistani
school (AlShams), built to compete with products like schoolerppakistan.com
(see `research/schoolerppakistan-reference.md` for the competitive
reference). Two campuses seeded by default: Roza Campus (Main) and Fast
Track Campus.

**Stack**: FastAPI + SQLAlchemy 2.0 + SQLite (dev) / Postgres-ready, JWT auth,
a vanilla-JS admin dashboard served as static files at `/`. No frontend
framework, no build step — `app/static/{index.html,app.js,style.css}` are
edited directly.

## Repository

- Git remote: ask the project owner for access.
- Branch: `main` (no other branches; all work has been committed straight
  to main and pushed after each verified change)
- The repo root the git history lives in is the `alshams-sms/` subfolder,
  not its parent `SCHOOL ERP SOFTWARE/` directory — that parent also
  contains an old `alshams-sms.zip` backup that predates git, likely safe
  to ignore/delete but hasn't been touched.

## Getting it running

```bash
cd alshams-sms
python -m venv venv                 # if not already present
venv\Scripts\activate                # Windows
pip install -r requirements.txt
cp .env.example .env                 # already done in this checkout — real
                                      # secrets are in .env, gitignored
python -m scripts.seed               # idempotent: roles, branches, super admin
uvicorn app.main:app --reload
```

Visit `http://localhost:8000/` for the dashboard, `/docs` for Swagger.

**Default login**: `admin@alshams.edu.pk` / `ChangeMe123` (also in
`credentials.txt`, gitignored). The dashboard auto-logs in with these on
page load in its current form — see Known Issues below.

**Handing this to someone else with zero setup on their end**:
- Share `AlShamsSMS-Standalone.zip` (~27 MB, PyInstaller-frozen, bundled Python, 344 real & enrolled students in `alshams.db`).
- Recipient extracts the zip and double-clicks `Run_AlShamsSMS.bat` (or `AlShamsSMS.exe`).
- Browser automatically opens to `http://127.0.0.1:8000/`. Login: `admin@alshams.edu.pk` / `ChangeMe123`.
- Multi-PC access over school Wi-Fi is enabled by default via `0.0.0.0` binding.
- Plain-language sharing instructions are preserved in `HOW_TO_SHARE_WITH_OTHERS.txt`.

## Current feature state

Everything below has a working API and dashboard UI, verified end-to-end (exercised against a live server via `scripts/test_all_23_modules.py` and `scripts/verify_all_advancements.py`):

- **Branches & RBAC**: JWT authentication, branch scoping (`Roza Campus`, `Fast Track Campus`), super_admin / branch_admin / teacher / parent / student roles.
- **Students**: Complete 19-field SRD model, auto-generated `ADM-YYYY-####`, 10 real Pakistani student profiles enrolled, printable PVC ID cards, document attachment vault, branch transfer.
- **Fees & Challans**: Structures, monthly invoice generation, 1D vector barcodes (Code 39), Raast / 1-Bill digital payment info (IBAN), 2-part and 3-part printable vouchers, Cashier Rapid Barcode Scanner (⚡ 1-click collection).
- **Communication & WhatsApp Automation**: 1-click WhatsApp Fee Reminders (polite Urdu format with balance and due date) and Daily Absentee Alerts with pre-formatted `wa.me/` URLs.
- **Attendance**: Manual marking, class sheets, "Mark All Present", `half_day` status, Biometric & RFID device gateway, and live hardware punch simulator.
- **Timetable**: Conflict-free schedule matrix with automated teacher/section/room clash detection (HTTP 409).
- **Exams & Report Cards**: Exam creation, subject marks entry, percentages, grades, class ranking (1st, 2nd, 3rd), and comprehensive printable Term Progress Report Cards.
- **Promotions & Certificates**: Batch promotion engine (promote/repeat/graduate) and official printable certificates (School Leaving, Transfer, Character).
- **Accounts & Payroll**: Expense tracker, profit & loss summary, staff salary structures, and monthly payslips.
- **Transport & Library**: Bus routes, vehicle fleet tracker, student transport allocations, library book catalog, and issuing workflow.
- **Admissions & Discipline**: Inquiry pipeline with follow-up dates, disciplinary incident logging visible on student profiles.
- **Backup & Recovery**: 1-click database download, automated timestamped local SQLite snapshot manager (`POST /settings/backup/create`), and download by filename.
- **Smart Bulk Importer**: Excel / CSV auto-detector for students, staff, expenses, books, and vehicles (`app/services/smart_import.py`).

### RBAC model

Every mutating/admin-only endpoint checks `current_user.role.name` via a
per-router `_require_manager`-style function (super_admin + branch_admin
allowed; teacher additionally allowed for attendance marking and exam marks
entry). Branch scoping is separate and orthogonal: `require_branch_scope`
in `app/core/deps.py` returns `None` for super_admin (sees everything) or
the caller's own `branch_id` otherwise (hard-enforced, not overridable by
query params). Both layers exist on every module added/touched this
session — check for both when adding new endpoints, since it's an easy
gap to introduce (see Changelog for the RBAC bugs that existed before this
session).

## What's NOT built / known gaps

Ordered roughly by how likely they are to bite:

1. **Dashboard auto-login is unconditional.** `app/static/app.js`
   (`autoLogin()`, called from `checkAuth()`) logs in as the default super
   admin on every page load with no environment check. Fine for a single
   developer's `localhost`. **Must be removed or gated behind
   `ENVIRONMENT=development` before this is ever deployed anywhere another
   person could reach it.** Left alone deliberately — the user was asked
   and chose not to fix it yet.
2. **No parent/student self-scoping.** The roles exist and RBAC enforces
   them, but there's no `Student.user_id` / guardian-login linkage, so a
   parent/student portal showing only "my own child's" data isn't possible
   yet — only branch-level scoping exists. No registration flow creates
   parent/student logins in the first place either.
3. **No real SMS/WhatsApp sending.** `NotificationLog` (in
   `app/models/communication.py`) is a plain log table with nothing
   writing to it — no gateway integration. The Notices module (in-app
   announcement board) is fully functional and separate from this.
4. **Alembic is uninitialized.** `alembic/versions/` is empty; schema
   changes rely on `Base.metadata.create_all()` in `main.py`, which is
   additive-only (fine for adding tables/columns with defaults, unsafe for
   renames/drops). Fine for now, will need real migrations before
   production with a persistent Postgres database.
5. **No automated test suite.** `scripts/test_audit.py` is a manual
   integration script that hits a running server and a persistent dev
   database — it is **not idempotent** (re-running it against the same DB
   without resetting will report different imported/updated counts than a
   fresh run, that's expected, not a bug).
6. Default super admin password (`ChangeMe123`) is still live; change it
   and delete `credentials.txt` before this leaves your machine.

## Dev database note

`alshams.db` (gitignored) now has test data from this session's
verification work: a `test.teacher@alshams.edu.pk` staff account, a couple
of test vehicles/books/expenses/notices, and an admissions inquiry. Harmless
but visible if you open the dashboard. Reset with a fresh
`python -m scripts.seed` (won't remove existing rows, only adds missing
seed data — for a truly clean slate, delete `alshams.db` first) if you want
a clean slate before real data entry, or ask a future session to clean it
up.

## Suggested next priorities

In rough order of value-to-effort:

1. **Fix the auto-login** before this ever runs anywhere but your own
   machine — small change, real security exposure otherwise.
2. **Feed it real data** via the smart importer (`/importer/detect` then
   `/importer/auto`, or the "Smart Import" button in the dashboard) — it's
   built and tested, just needs your actual student/staff/expense/etc.
   spreadsheets.
3. **Alembic** — worth wiring up once the schema feels stable, before
   moving off SQLite.
4. **Parent/student portal** — the bigger lift; needs a
   `Student.user_id`/guardian-login design decision before any UI work.
5. **SMS/WhatsApp gateway** — needs picking a provider (the reference doc
   mentions "LinkOne Gateway" as what a comparable Pakistani ERP uses)
   before `NotificationLog` becomes useful.

## How this session worked

Audited the whole codebase first (models/routers/schemas cross-check found
6 fully-modeled-but-unexposed tables and several RBAC gaps), fixed the RBAC
gaps, built and verified the 6 missing modules' APIs, then added the smart
importer and dashboard UI on top. Every commit was tested against a live
server before being pushed — API changes via direct HTTP calls (including
negative/RBAC tests with a real non-admin token), UI changes via a
Playwright script driving a real headless Chromium instance (screenshots
+ console-error checks), not just "the code looks right." Worth continuing
that habit — this app has no CI and no test suite, so a live-server check
before pushing is currently the only safety net.

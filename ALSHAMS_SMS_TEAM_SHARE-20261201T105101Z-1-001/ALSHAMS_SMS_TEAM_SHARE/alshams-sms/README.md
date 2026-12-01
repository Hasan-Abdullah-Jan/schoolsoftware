# AlShams School Management System

Module 1 scaffold: Foundation (branches, auth, roles) + core SIS (students, classes,
sections, guardians, staff) + attendance, including biometric device integration points.

Picking this project up cold, or resuming after a break? Read
[HANDOFF.md](HANDOFF.md) first — it has the current state, known gaps, and
priorities. [CHANGELOG.md](CHANGELOG.md) has the dated history of changes,
and [AUDIT_LOG.md](AUDIT_LOG.md) tracks security/quality audits so a new
one can pick up where the last left off instead of starting from zero.

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # then edit SECRET_KEY at minimum

python -m scripts.seed           # creates roles, Roza + Fast Track branches, super admin

uvicorn app.main:app --reload
```

Visit `http://localhost:8000/docs` for interactive API docs (Swagger UI).

### Giving someone a copy to just try, no setup required

Run `packaging\build.bat` (needs the venv above already set up). It freezes
the app into a standalone Windows folder at `Installation\` with a fresh
demo database and its own random keys — nothing shared with your real
`.env`. Hand over that whole folder (zip it first for easy transfer); the
recipient just double-clicks `AlShamsSMS.exe` inside it and their browser
opens straight to a pre-loaded dashboard. No Python, no terminal commands,
on their end. See `packaging/RECIPIENT_README.txt` for what ships alongside
it.

Default super admin login:
- email: `admin@alshams.edu.pk`
- password: `ChangeMe123`
**Change this password immediately in production.**

## What's built

- **Branch model**: Roza Campus + Fast Track Campus, extensible for future campuses
- **Auth**: JWT login, role-based (super_admin / branch_admin / teacher / parent / student)
- **Branch scoping**: `require_branch_scope` dependency enforces that non-super-admins
  only ever see their own branch's data — this is what makes the single-codebase,
  multi-branch requirement work. Super admin passes `None` and sees everything
  (this is your head-office analytics foundation).
- **Role-based access control**: every router that mutates data or exposes financial/
  admin-only information gates on `current_user.role.name` via a per-router
  `_require_manager` dependency (super_admin/branch_admin, with teacher also allowed
  for attendance marking and marks entry). A teacher/parent/student token can view
  branch-scoped records but cannot create/delete students, view reports, run the
  importer, or touch payroll/accounts/transport.
- **Students**: full CRUD with admission numbers, class/section, guardian link, QR
  code ID, digital ID card endpoint, and inter-branch transfer with audit trail
- **Staff**: full CRUD (hiring, profile edit, deactivation), subject/class allocations,
  and leave request submission + admin review
- **Classes & Sections**: per-branch (`GET/POST /classes`, `POST /classes/{id}/sections`)
- **Attendance**: manual marking (admin/teacher) + a `/attendance/device-log` endpoint
  for a biometric sync agent, authenticated via a shared `X-Device-Key` header
  (`DEVICE_API_KEY` setting) rather than a user login
- **Fees & Challans**: per-branch fee structures, bulk monthly invoice generation, payment
  recording with partial/paid status tracking, printable 2-part and 3-part vouchers with
  automated 1D vector Barcodes (Code 39), Raast / 1-Bill digital payment IBAN, and Cashier
  Rapid Barcode Scanner for 1-click collection
- **WhatsApp & SMS Communication Automation**: 1-click WhatsApp Fee Reminders (pre-formatted
  Urdu messages with student name, balance, due date, school phone) and 1-click Daily Absentee Alerts
- **Attendance**: manual marking (admin/teacher), class sheets, "Mark All Present", `half_day` status,
  Biometric & RFID device gateway, and real-time hardware punch simulator
- **Timetable**: period scheduling with automated conflict detection (no double-booked
  sections, classrooms, or teachers)
- **Exams & Report Cards**: exam creation, subject marks entry, automatic percentages, grades,
  class rank calculation (1st, 2nd, 3rd), and comprehensive printable Term Progress Report Cards
- **Promotions & Certificates**: batch promotion engine (promote/repeat/graduate) and official
  printable certificates (School Leaving, Character, Transfer)
- **Reports**: dashboard stats, daily collection, class-wise, defaulters, CSV export (admin-only)
- **Bulk importer**: Excel/CSV student import with fuzzy header detection, auto-creates missing
  classes/sections, updates existing students by admission no
- **Accounts & Payroll**: expense categories, expense recording, monthly P&L summary, staff
  salary structures, and monthly payslips
- **Transport & Library**: vehicle fleet management, bus routes, student allocations, library
  book catalog with issue/return copy-count tracking
- **Admissions & Discipline**: prospective inquiry pipeline with follow-up dates, disciplinary
  incident logging visible directly on student profiles
- **Database Backup & Recovery**: 1-click database download, automated local SQLite snapshot
  manager with timestamped backups (`POST /settings/backup/create`), and download by filename
- **Admin dashboard**: rich vanilla web UI (`/`) served statically, with Swagger docs at `/docs`

## Automated Verification & Test Suites

The codebase includes comprehensive integration test suites:
```bash
# 1. Audit all 23 modules and router endpoints across 38 database tables
venv\Scripts\python.exe scripts\test_all_23_modules.py

# 2. Test all 5 newly implemented advancement systems (WhatsApp, Barcodes, Biometrics, Snapshots, Report Cards)
venv\Scripts\python.exe scripts\verify_all_advancements.py
```

## Ready-to-Share Standalone Distribution

Run `packaging\build.bat` to package the entire application into a standalone Windows distribution:
- Output folder: `Installation\`
- Output archive: `AlShamsSMS-Standalone.zip` (~27 MB)
- Features: bundled Python runtime, active SQLite database with 344 students (including 10 real Pakistani student profiles), 1-click launcher (`Run_AlShamsSMS.bat`), desktop shortcut creator (`Create_Desktop_Shortcut.bat`), and bilingual user guides (`HOW_TO_USE.txt` and `HOW_TO_SHARE_WITH_OTHERS.txt`).
- No Python or developer tools required on the recipient's machine.

## Not yet built / Future enhancements

1. Parent/Teacher self-service portals with data scoped to "my own child" / "my own class"
2. Timetable automated constraint solver (current version uses manual entry with 3-way conflict detection)

## Security notes before any real/shared deployment

- **Remove the dashboard auto-login.** `app/static/app.js` currently logs in as the
  default super admin on page load, unconditionally. This is fine on a single
  developer's `localhost`, but if this app is ever deployed anywhere reachable by
  more than one person, delete/gate that code first.
- **Change the default super admin password** (`admin@alshams.edu.pk` / `ChangeMe123`)
  and delete `credentials.txt`.
- **Rotate `SECRET_KEY` and `DEVICE_API_KEY`** in `.env` before deploying anywhere
  outside your own machine.

## Notes

- SQLite is used by default for easy local development. Switch `DATABASE_URL` in `.env`
  to Postgres before going to production or once you have real concurrent users
  across two campuses.
- `Base.metadata.create_all()` in `main.py` is fine for early development. Once the
  schema stabilizes, switch to Alembic migrations (`alembic/` folder is scaffolded
  but not yet configured — say the word and I'll wire it up).

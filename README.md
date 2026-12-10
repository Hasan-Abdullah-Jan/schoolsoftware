# AlShams School OS

A calm, complete operating system for a school — built for Pakistani schools first, ready for anywhere.
One app, four experiences: **Principal**, **Accountant**, **Teacher**, **Student & family**.

## What it does

| Area | Highlights |
|---|---|
| **Today** | Role-specific home: what needs doing now (unmarked classes, pending leave, vouchers not generated, marks ready to publish). |
| **Students** | Admission in 6 fields, sibling & duplicate detection, auto admission no., family login, profile with attendance calendar, results trends, fees, timeline, notes, documents. Withdraw / re-admit / change section — history is never lost (year-wise enrollments). Excel/CSV import with preview. |
| **Attendance** | Everyone-present-by-default marking with keyboard shortcuts, approved leave auto-excused, school-wide overview with one-tap call/WhatsApp to absentees' parents, staff attendance, monthly register. |
| **Academics** | Classes, sections, subjects, subject teachers; timetable with clash blocking and a one-click **auto-generator**; homework with per-student checking. |
| **Exams** | Marks entry with live validation (all-or-nothing saves), ranks, subject analysis, section comparison, publish/unpublish, printable report cards with attendance, class average and previous-exam comparison. |
| **Fees** | Monthly vouchers in one click (preview first; idempotent), class tuition + monthly charges, concessions, automatic sibling discount, one-off charges, late fines, 3-copy bank challans, oldest-first payment allocation, receipts, voids with reason, defaulters with WhatsApp reminders, daily cash book. |
| **Finance** | Cash-basis income vs. spending, expenses by category, payroll with absence deductions, payslips. |
| **Insights** | Early-intervention alerts (low/falling attendance, absence streaks, lateness, falling scores, failing subjects, missing homework, fee arrears) — **each with its evidence**. |
| **Ask** | Ctrl/⌘ K: search anything, or ask in plain words — "students with fees above 20k", "who is absent today", "lowest attendance this month", "class toppers". Families can ask "when is the next exam?", "what homework is due?". Runs offline on the school's own data. |
| **Office** | Student records with photos and IDs, printable ID cards and admission record, certificates (leaving/character/bonafide), custom expense & income heads, other income, daily cash-in-hand book with bank deposits, yearly fee record, defaulter letters, date sheets, award lists, parent WhatsApp/SMS centre, year-end promotion. |
| **Everything else** | Notices with read receipts, school calendar & holidays, leave requests, multi-campus, academic years, settings (branding, bank, grading scale, pass mark, working days), users & access, full audit log, one-click backup. |

## Access levels

| Feature | Principal | Accountant | Teacher | Student / family |
|---|:-:|:-:|:-:|:-:|
| Today dashboard, Ask (Ctrl K), notices, calendar | ✓ | ✓ | ✓ (own classes) | ✓ (own child) |
| Student list & profiles | ✓ | ✓ (no medical notes) | own classes, no fees | own profile |
| **Student records** — photos, IDs, full admission & personal data, Excel export, ID cards | ✓ | ✓ | — | — |
| Admission (new student), admissions pipeline | ✓ | ✓ | — | — |
| Custom tuition, concessions, withdraw / re-admit, family logins | ✓ | — | — | — |
| **Certificates** — leaving, character, bonafide (numbered register) | ✓ | — | — | — |
| Attendance marking & monthly register | ✓ | — | own classes | own calendar |
| Staff attendance, staff records, payroll & payslips | ✓ | — | — | — |
| Timetable editing & auto-generate | ✓ | — | view | view own |
| Homework | ✓ | — | own subjects | view own |
| Exams: marks entry | ✓ | — | own subjects | — |
| Exams: publish results, subjects & totals, **date sheet** editing | ✓ | — | view | date sheet + published results |
| **Award lists**, report cards (print) | ✓ | — | ✓ | own report cards |
| Fees: vouchers, receive fee, receipts, defaulters, **yearly fee record**, **defaulter letters**, day book | ✓ | ✓ | — | own vouchers & receipts |
| Void receipts, adjust/cancel vouchers, late fines | ✓ | — | — | — |
| Finance: **cash in hand**, **bank deposits**, expenses, **other income**, **account heads** | ✓ | ✓ | — | — |
| **Parent messages** (WhatsApp/SMS): absentees · fee reminders · whole class | ✓ | fee reminders · class | absentees · own class | — |
| Leave requests | approve all | own | approve own class, request own | apply |
| Insights (early-intervention alerts) | ✓ | — | own classes | — |
| Settings, users & access, audit log, backup, **year-end promotion** | ✓ | — | — | — |

Rules are enforced on the server for every endpoint (`app/deps.py` and each router), not just hidden in the UI.

## Run it locally (Windows)

Double-click **`start.bat`**. First run installs everything (needs Python 3.11+), then opens `http://127.0.0.1:8000`.
On first open you either **create your school** or **load the demo school**.

Mac/Linux: `./start.sh`.

Manual:
```bash
pip install -r requirements.txt
python -m app.seed            # optional: load the demo school
uvicorn app.main:app
```

All data lives in `data/` (SQLite database, uploads). Back up that folder, or use **Settings → Backup**.

### Demo logins
| Role | Username | Password |
|---|---|---|
| Principal | principal@alshams.edu.pk | principal123 |
| Accountant | accounts@alshams.edu.pk | accounts123 |
| Teacher | ayesha.khan@alshams.edu.pk | teacher123 |
| Student / family | `<year>-0001` (shown on the sign-in page) | student123 |

## Vercel preview

The repo deploys as-is (`vercel.json` → `api/index.py`). On Vercel the database is created in `/tmp` and filled with the demo school automatically on cold start, so **preview data is temporary** and can reset when the server restarts. Set an `ALSHAMS_SECRET` environment variable in Vercel for stable sign-ins across deployments. For real use, run locally (or on a server with a persistent disk).

## Tests

```bash
pip install pytest httpx
python -m pytest -q
```

## Stack

FastAPI · SQLAlchemy 2 · SQLite (WAL) · vanilla ES-module front end (no build step, no external JS) · stdlib PBKDF2 passwords and HMAC-signed sessions.

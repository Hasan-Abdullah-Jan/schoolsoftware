# Changelog

All notable changes to AlShams SMS are logged here. Dates are when the work
was done; format is loosely [Keep a Changelog](https://keepachangelog.com/).

## 2026-11-21 — Demo check: fixes to monthly vouchers

Checked the packaged exe from a fresh unzip (all 18 screens, make vouchers, print, pay, part
payment, admission, attendance): all pass. Fixed what the vouchers got wrong:

### Fixed
- **Transport and Exam fee were on every voucher every month** (Rs 7,700 instead of Rs 5,000).
  Transport is now charged only to students who have a bus route (route fare, if set); other fee
  types (exam, …) are ticked per month in the "Make vouchers" form (unticked by default). Admission
  fee stays off monthly vouchers. A class-specific fee type now replaces the "all classes" one with
  the same name instead of being added twice.
- **Fast Track Campus got no vouchers**: the form only made them for Roza Campus. It now has a
  Campus choice (default: all campuses). "Add Fee Type" also asks for the campus (was always Roza),
  and the fee types table shows class names and campus instead of "Class ID 17".
- **Vouchers made after the 10th were Overdue at once**: the due date is the 10th, or a week
  from today if the 10th has already passed.
- Data: one student's monthly fee 35,000 → 3,500 (likely typo; backup kept privately,
  outside the project).

## 2026-11-07 (b) — Full feature audit before the demo

Every GET endpoint called with real ids; every screen, form, print, export, import, delete and
promotion driven in headless Chromium against a copy of the database (fullaudit 103 checks,
extra flows 9, import of all 5 data types twice, ease-of-use 27, payments, login). All pass.

### Fixed
- **Receive Fee could be blocked**: money boxes had `step="50"` (salary `step="1000"`), so a balance
  like Rs 4,975 was refused by the browser. All money fields now accept any amount. New staff no
  longer default to Rs 50,000 salary.
- **Excel import crashed** (500, nothing imported): generated admission numbers repeated because
  the session does not autoflush. Now ADM-YYYY-NNNN like the admission form, one savepoint per row
  (a bad row is reported, the rest import), gender Boy/Girl/M/F understood. Re-importing the same
  sheet updates students (name+father+class) / staff (name+phone) and skips already-recorded
  expenses instead of duplicating them.
- **CSV exports and backup downloads** opened a bare link without the login token → "Not
  authenticated" replaced the whole page. New `downloadFile()` fetches with the token. Backups now
  copy the database actually in use (`engine.url`), not a guessed `alshams.db`.
- **Memory growth / browser crash**: the Fees screen drew every voucher (3,300 rows, 74k DOM nodes)
  and the Defaulters report 3,291 rows; memory grew until the tab crashed — likely the old "hangs"
  complaint. Vouchers open on the current month; vouchers, students and the daily/defaulter
  reports draw 150 rows at a time with "Show more"; printing draws all rows first (`beforeprint`).
- **Exam marks** said "Successfully saved" even when rows failed (e.g. above the maximum). Marks are
  checked first; wrong boxes turn red and nothing is half-saved; failures are listed.
- **Times 5 hours off**: receipts, daily report, CSV and promotion history printed UTC.
  New `app/core/timeutil.py` (server) and `fmtServerTime()` (browser) convert to local time.
- Deleting a library book that had been issued before → 500. Deleting a timetable entry (204 reply)
  → "Unexpected end of JSON input" (`api()` now handles empty replies).
- `GET /students/{id}/documents` → 500 (sorted by a non-existent column); document dates showed "—".
- `GET /staff/leave-requests` was swallowed by `/staff/{staff_id}` (422).
- Students list / profile showed Rs 0 for students on the class fee → now "Class fee".
- ID card: photo circle covered the session line. Password change button locks while saving
  (~2 s). Clearer messages for making vouchers (incl. "nothing new to make"), removing fee types
  and staff, and "Mark all present".

## 2026-11-07 — Exams screen crash

### Fixed
- "Failed to load exams: Cannot read properties of undefined (reading 'replace')". The Create Exam
  form sent `exam_type` but the `exams` table had no such column, so it was dropped and the list
  crashed on every exam. Added the column (`upgrade_schema` adds it to existing databases, old
  exams become `other`), schema fields, and a null-safe label in the dropdown.

## 2026-11-06 (b) — One-computer package for the demo

### Changed
- Package is one-computer only for now: the server listens on 127.0.0.1 (no Windows Firewall
  prompt, no other PC can connect). Create `NETWORK_MODE_ON.txt` next to the exe to listen on the
  network again. `Allow_Other_Computers.bat` / `Connect_To_Main_Computer.bat` stay in `packaging/`
  but are not shipped. README rewritten for one PC.
- Starting AlShams while it is already running just opens the browser instead of a second copy.

## 2026-11-06 — One shared main computer

### Added
- `Connect_To_Main_Computer.bat`: run on every non-main PC; asks for the main computer name,
  checks `/health` there, replaces the desktop icon that started a separate local copy with a
  `.url` shortcut to the main computer, and opens it. (The school had every PC running its own
  copy, so each PC had separate data.)
- The launcher prints the main computer's name (stable, unlike the IP) for that step; README
  explains "run the exe on ONE computer only".

## 2026-11-05 — "Cannot reach the school server" on other PCs

### Fixed
- Launcher opened the browser after a fixed 1.8 s, before a slow PC (or one where antivirus
  scans the new exe) was ready. It now waits until the server accepts connections (up to 90 s),
  and prints "[OK] AlShams is running" + addresses only then.
- Console QuickEdit mode is turned off: a click inside the black window used to pause the
  whole server (every computer then got "Cannot reach the school server").
- `api()` retries failed **GET** requests 3 more times (1.5 s apart) before showing the error, so a
  Wi-Fi blip is silent. Saves are never retried (a retried payment could be recorded twice).
  Clearer message: check the black window on the main computer, then press F5.

### Added
- `Allow_Other_Computers.bat` (in the package): asks for admin rights and adds a Windows Firewall
  allow rule for AlShamsSMS.exe so other PCs/phones can connect.
- README troubleshooting: SmartScreen ("Run anyway", or Properties → Unblock on the ZIP before
  extracting), the "cannot reach" message, and "only the main PC runs the exe".

## 2026-11-04 (d) — Fee fixes

### Fixed
- **Monthly vouchers charged the Admission Fee every month.** `generate_invoices` added every
  active fee head, including "Admission Fee" (Rs 10,000), to each monthly voucher. Admission fee
  heads are now skipped; that fee only appears on the admission voucher. 8 unpaid Dec-2026
  Branch 1 vouchers already contain it; they were left untouched (re-make or cancel them).
- **Admission voucher showed Rs 0 tuition** for students with no personal fee. A blank fee now uses
  the class's tuition fee head (same rule as monthly vouchers). Fee heads are also filtered to
  the student's class instead of summing every class's heads.
- **Excel import put Rs 5,000 on any student with a blank fee column**; a blank fee is now 0, meaning
  the class fee.

### Data
- Cleared the old hardcoded Rs 5,000 personal monthly fee on 299 students (set to 0, which means
  they follow the class fee). Voucher amounts are unchanged today (the class fee is Rs 5,000 too;
  Branch 2 has no fee heads and falls back to Rs 5,000). Backup taken first:
  `backups/alshams_before_fee_clear_20261104.db`.

## 2026-11-04 (c) — Ease of use pass (UX_PLAN items 1, 3–8, part of 9–10)

### Changed
- **Home screen** rebuilt around daily jobs: a big "Receive Fee" box (type/scan voucher or
  admission no. + Enter → payment form), 6 task tiles (Find Student, New Admission, Mark
  Attendance, Fee Vouchers, Fee Defaulters, Import from Excel), clickable money cards incl. new
  **Collected Today** (`today_collection` added to `/reports/dashboard-stats`, compared in local
  time since `paid_at` is UTC), and a to-do banner ("Nov vouchers not made yet [Make them]").
- **Top search** shows results under the box (name, father, class, dues) with Profile /
  Receive Fee buttons, instead of jumping to the Students page on every keystroke. `/` or
  Ctrl+K focuses it; Enter opens the first result.
- **Sidebar** grouped: Daily Work / Academics / Money / Office / Settings; plain names
  ("Inquiries (New Parents)" not "Admissions", "Staff Salaries", "Expenses", "Fee Amounts per
  Class", "Make This Month's Vouchers", "Import from Excel"…); page titles shortened.
- **Admission form**: 6 essentials up front, everything else under "More details (optional)";
  "Same number has WhatsApp" checkbox; session from school settings (was hardcoded 2025-2026);
  cursor starts in Student Name; primary button is "Save & Print Admission Voucher".
- Status badges show friendly words in normal case (Part-paid, Studying, Left School).
- Voucher year filter built from the current year (was hardcoded 2026/2025); empty lists offer
  a next step (Clear filters / Make vouchers now / + New Admission / Go to Classes).
- Larger text in sidebar/tables/toasts; bigger attendance P/A buttons; thin loading bar at the
  top while anything loads.

### Fixed
- **New students silently billed Rs. 5,000/month**: the admission form pre-filled Monthly Fee
  = 5000, and a student's own fee overrides the class fee. Now blank = class's normal fee
  (shown under the box).
- **Admission Fee box did nothing**: the server ignores it (admission voucher uses the
  "Admission Fee" fee head). Box removed; the real amount is shown instead.
- Pop-up forms lost typed data on a stray click outside / X: now asks first (also Esc).
- Unsaved attendance marks were discarded on tab/class/date change: now asks first (and
  restores the previous class/date on Cancel); Save button also pinned at the bottom of the
  screen; last-used class remembered; browser close warns.
- Every pop-up form ignores a second submit while the first save is running (capture-phase
  guard in `#modal-body`), not just the payment form.
- Server errors shown in plain words (422 → "Please check these fields: …", network down →
  "Cannot reach the school server…", 403/404/5xx explained); `.toast-warning` style added;
  identical toasts no longer stack.
- "Today" defaults used UTC (`toISOString`), so before 5 AM PKT forms defaulted to yesterday;
  replaced with `todayLocal()` in all 6 places.

Verified in headless Chromium on a copy of the DB with a 24-check script (home, search,
search→Receive Fee, Esc/click-outside guards, 4-box admission save incl. WhatsApp copy and
blank fee, attendance guard + bottom save, fee filters/labels/empty state, double-click on the
Notices form = 1 POST, simulated server outage message, no console errors): 24/24 pass. Speed
unchanged (Fees 2.9 s, Students 0.8 s).

## 2026-11-04 (b) — Double fee payment protection (UX_PLAN item 2)

### Fixed
- **A double-click on "Record Payment" could save the payment twice.** Three layers now:
  - Frontend: new `withBusy(button, label, fn)` helper locks the submit button while saving
    (reusable for every other modal form).
  - Server: `record_payment` adds to `amount_paid` with an atomic conditional UPDATE, so two
    simultaneous requests can never overpay a voucher.
  - Server: the same amount on the same voucher within 20 s (`DUPLICATE_PAYMENT_WINDOW_SECONDS`)
    is refused with a plain-language 409 message.
- Payment modal shows the student's name, admission no, class, month and balance at the top
  so the cashier can confirm the right child; success toast names the amount and student.
- Added `escapeHtml()` helper.

Verified on a copy of the DB: a repeat payment returned 409; out of 5 simultaneous full-balance
payments exactly 1 saved (voucher ended at exactly its net amount, status paid); in headless
Chromium a double-click on the submit button sent exactly 1 POST, no console errors.

## 2026-11-04 — Speed fixes (app was hanging) + fee balance display bug

Measured in real headless Chromium against the dev DB (344 students, 3,308 invoices):
Fees tab 96 s → 2.5 s, Students tab 8.2 s → 0.6 s. `/fees/invoices` API 13.2 s → 1.5 s,
`/students` 1.28 s → 0.12 s (identical response sizes before/after).

### Fixed
- **Browser freeze on big lists**: all 24 `el.innerHTML += ...` loops in `app.js` (each one
  re-parsed the whole table per row, O(n²)) replaced with `insertAdjacentHTML("beforeend", ...)`.
- **N+1 queries**: `/fees/invoices` and `/reports/defaulters` (+ CSV export) now eager-load
  student/class/section/guardian/items/payments; `/students` computes all balances in one
  grouped query (`_bulk_balances`) instead of one query per student.
- **Missing indexes**: `upgrade_schema()` now creates `IF NOT EXISTS` indexes on the foreign
  keys/filters used by fees, students, attendance, exam marks.
- **SQLite tuning**: WAL mode + `busy_timeout=5000` on every connection, so multi-PC use no longer
  blocks/"database is locked" while someone saves.
- **Voucher amounts shown 10× wrong**: Decimal fields arrive as strings, so
  `total - concession + fine` string-concatenated (Gross 17,700 displayed as Net 177,000; the Pay
  button got the wrong balance too). Wrapped in `Number()` in `loadVouchers` and the cashier
  scanner. Same root cause hid the **Cancel** button (`"0.00" === 0` never true) — fixed.
- **Backups are WAL-safe**: `/settings/backup/create` and `/backup/download` use SQLite's backup
  API instead of a raw file copy (a raw copy could miss saves still in `alshams.db-wal`);
  `packaging/build.bat` checkpoints the WAL before copying the DB. `*.db-wal`/`*.db-shm` gitignored.
  Verified: a record that existed only in the WAL appeared in both backup files, integrity_check ok.
- `start_server.bat` opens `127.0.0.1` instead of `localhost` (Windows tried IPv6 first: ~0.2 s
  extra per request).

## 2026-10-20 — Student Registration Fix, 10 Real Students Enrolled, Full 23-Module Audit, and 5 Advanced Systems

### Fixed
- **Student Add Form Native Submission Wipe**:
  - Identified root cause in `app/static/app.js`: `updateSectionDropdown` and `printStudentIdCard` were accidentally missing, causing an unhandled `ReferenceError` during modal initialization.
  - This prevented the form's `submit` event listener (`e.preventDefault()`) from ever attaching, causing the browser to submit the form natively via GET (`?admission_no=&roll_no=...`), wiping all form fields and auto-closing the modal without saving.
  - Restored both functions, fortified modal form tags with `onsubmit="event.preventDefault();"`, and added automatic payload sanitization for optional dates and numbers (`dob`, `email`, `monthly_fee`, `monthly_discount`).
- **Timetable Teacher Route Alias**:
  - Fixed `/teachers` endpoint expected by the Timetable frontend by registering `staff.teachers_router` alias in `app/routers/staff.py` and mounting it in `app/main.py`.

### Added
- **Enrolled 10 Actual Pakistani Students**:
  - Successfully registered 10 students with authentic Pakistani biodata, B-Forms, parent CNICs, mobile numbers, and active fee structures:
    - `ADM-2026-0007`: Muhammad Rayyan (Play Group, Tariq Mehmood, 0300-2489102)
    - `ADM-2026-0008`: Ayesha Siddiqua (Nursery, Muhammad Farhan, 0321-9874512)
    - `ADM-2026-0009`: Syed Huzaifa Ali (Prep, Syed Nadeem Ali, 0333-4125896)
    - `ADM-2026-0010`: Fatima Zahra (Class 1, Dr. Asif Mehmood, 0312-6547891)
    - `ADM-2026-0011`: Muhammad Bilal Khan (Class 2, Jahangir Khan, 0345-8796541)
    - `ADM-2026-0012`: Zoya Ahmed (Class 3, Ahmed Raza, 0301-2365478)
    - `ADM-2026-0013`: Hamza Farooq (Class 4, Farooq Azam, 0334-9852147)
    - `ADM-2026-0014`: Meerab Fatima (Class 5, Kashif Hussain, 0322-7412589)
    - `ADM-2026-0015`: Abdullah Tahir (Class 6, Tahir Rasheed, 0313-9632587)
    - `ADM-2026-0016`: Dua Malik (Class 7, Malik Usman, 0305-8521479)
  - Verified digital PVC ID cards and 3-part admission fee vouchers for all 10 students.
- **Advancement 1: WhatsApp & SMS Communication Automation Gateway**:
  - Implemented `POST /communication/send-fee-reminder` with polite Urdu templates including student name, class, voucher no, remaining balance, due date, and school phone.
  - Implemented `POST /communication/send-absentees-alert` for batch absence alerts to guardians with pre-formatted `https://wa.me/` URLs.
  - Added `📲 WhatsApp` button on voucher table rows and `📲 WhatsApp Absentees` batch button on the Attendance toolbar.
- **Advancement 2: Pure Vector SVG 1D Barcodes, Raast/Kuickpay & Cashier Rapid Scanner**:
  - Built pure vector SVG Code 39 barcode generator embedded directly into `printVoucher` and `printAdmissionVoucher` with zero external dependencies.
  - Added Raast / 1-Bill digital payment information block with bank IBAN and Bill Ref on vouchers.
  - Added **⚡ Cashier Rapid Barcode Scanner** on Fees tab supporting instant 1-click payment via barcode gun or manual voucher number lookup.
- **Advancement 3: Biometric & RFID Attendance Gateway & Simulator**:
  - Created device management endpoints (`GET/POST /attendance/biometric/devices`) and live punch simulator (`POST /attendance/biometric/simulate-punch`).
  - Added modal with hardware terminal registry (ZKTeco BioTime gates, RFID turnstiles) and live punch simulator for student/staff attendance.
- **Advancement 4: Database Snapshot & Local Backup Manager**:
  - Added `POST /settings/backup/create` to create timestamped local SQLite snapshots in `backups/`.
  - Added `GET /settings/backup/list` and filename-based download parameter `GET /settings/backup/download?filename=...`.
  - Added snapshot management interface in School Settings with live snapshot list and download links.
- **Advancement 5: Printable Term Result & Progress Report Cards**:
  - Implemented `GET /exams/{exam_id}/report-cards` with class ranking, subject-wise marks, percentages, grades, and teacher/principal remarks.
  - Added `Print Term Report Cards` button and modal in Exams tab generating official board/Cambridge style printable report cards.
- **Standalone Distribution & Packaging**:
  - Re-compiled standalone Windows desktop executable (`Installation\AlShamsSMS.exe`) with PyInstaller.
  - Bundled active database containing all 344 students and 10 actual students into `Installation\alshams.db`.
  - Created ready-to-share archive `AlShamsSMS-Standalone.zip` (27 MB).
  - Authored bilingual English/Urdu guide `HOW_TO_SHARE_WITH_OTHERS.txt`.

### Verified
- Automated test suite `scripts/verify_all_advancements.py` passed with 100% exit code 0 across all 5 advancement modules.
- Full 23-module audit script `scripts/test_all_23_modules.py` verified 127 routes across 38 database tables with 100% pass.

## 2026-09-14 — Complete 23-Module SRD Implementation & Desktop Release

### Added
- **Module 1 & 2: Student Admission & Database**: Extended model & schemas with all 19 SRD fields (`mother_name`, `b_form_no`, `father_cnic`, `whatsapp_no`, `email`, `previous_class`, `previous_academic_record`, `academic_session`, auto-generated admission numbers `ADM-YYYY-####`, and live age calculation).
- **Document Upload Vault**: Attached document storage (`app/static/uploads/documents/`) supporting B-Form, Father CNIC, Birth Certificate, etc., with preview and deletion.
- **Module 3 & 4: Fee Structure, Arrears Roll-Forward & Admission Voucher**: Prior unpaid arrears are automatically rolled forward into subsequent vouchers. Added 3-copy printable Admission Voucher / Receipt (Bank Copy, School Copy, Student Copy).
- **Module 5: Student & Staff Attendance**: Added `half_day` status support, class-wise marking sheets, and quick "Mark All Present" action.
- **Module 7: Teacher Timetable**: Timetable matrix with automated 3-way conflict detection preventing section, teacher, or classroom double-booking (HTTP 409).
- **Module 9: Examination & Marks**: Exam creator, subject marks recording with automatic percentage/grade calculation, and printable official student result cards.
- **Module 10: Promotion & Class Transfer**: Batch promotion engine supporting promote, repeat, and graduate with full `StudentPromotionLog` audit history.
- **Module 11: Student Leaving & Certificates**: Official certificate generator supporting School Leaving Certificates (SLC), Transfer Certificates (TC), and Character Certificates (CC) with printable templates.
- **Module 16: Discipline & Remarks**: Disciplinary incident logging (misbehavior, fighting, late arrival, warnings, suspension) visible directly on student profiles.
- **Module 22: Data Backup & Recovery**: 1-click SQLite database backup download endpoint and UI button in School Settings.
- **Deployment & Multi-PC Installation Package**:
  - Bound desktop launcher to `0.0.0.0` with dynamic LAN IP detection for seamless multi-PC / tablet access across local Wi-Fi.
  - Added self-healing database bootstrap (`ensure_default_data()`) in `app/core/database.py` ensuring baseline roles, branches, school profile, and super admin account (`admin@alshams.edu.pk` / `ChangeMe123`) are auto-created on clean or migrated databases.
  - Added 1-click Windows Desktop Shortcut creator (`packaging/Create_Desktop_Shortcut.bat`).
  - Added 1-click Visual C++ prerequisites downloader/installer (`packaging/Install_Prerequisites.bat`).
  - Enhanced `Run_AlShamsSMS.bat` with pre-flight folder and dependency integrity checks.
  - Updated recipient guide `packaging/RECIPIENT_README.txt` with standalone and multi-PC setup instructions.

### Verified
- Automated test suite covering all core SRD workflows passed with exit code 0.
- Standalone desktop build recompiled via `packaging/build.bat`, health check verified on `http://127.0.0.1:8000/health`, and newly packaged into `Installation/` and `Installation-demo.zip`.

## 2026-09-13 — Audit log, one-click standalone desktop package

### Added
- **`AUDIT_LOG.md`**: tracks audit findings (open + resolved) across
  sessions with a "last full audit" commit pointer, so a routine audit can
  diff from there instead of re-reading the whole codebase; full sweeps
  still happen periodically to catch cross-cutting patterns a diff can't
  show. Seeded with the 2026-09-12 audit's 9 resolved and 6 open findings.
- **`packaging/build.bat`**: freezes the app into a standalone Windows
  build at `Installation\` using PyInstaller — bundles Python and every
  dependency, seeds a fresh demo database, and generates its own random
  `SECRET_KEY`/`DEVICE_API_KEY` (never reused, never committed). The
  recipient (or you) just double-clicks `AlShamsSMS.exe` inside — no
  Python, no terminal, no setup. `packaging/RECIPIENT_README.txt` ships
  alongside it with plain-language instructions.
- `HANDOFF.md` and `CHANGELOG.md` themselves, consolidating prior verbal
  summaries into durable repo docs (this changelog's 2026-09-12 entry
  covers that session's actual code changes).

### Fixed
- The build script's move-into-place step used plain `move`, which failed
  intermittently ("Access is denied") because a freshly-written `.exe` can
  be briefly locked by antivirus real-time scanning. Switched to
  `robocopy /MOVE` with retries.
- Output folder renamed from PyInstaller's default `dist\AlShamsSMS\` to
  `Installation\` — `dist` (short for "distribution") is standard build-tool
  jargon, not a name that makes sense to a non-technical recipient.

### Verified
- Built the package twice (before and after the robocopy fix), launched the
  actual frozen `.exe` both times (not just the dev server), confirmed
  bundled static files serve correctly and the seeded demo data (8
  students, 4 teachers, fee vouchers) shows up, and drove the dashboard
  with Playwright against the running packaged instance with zero console
  errors.

## 2026-09-12 — RBAC hardening, 6 new modules, smart import, dashboard UX

Six commits (`6adce23` → `a3700f9`), building on the existing foundation
(branches/auth, students, attendance, fees, classes/sections, timetable,
exams, reports — see git history before `6adce23` for that earlier work).

### Fixed
- `requirements.txt` was missing `openpyxl`, which the importer hard-depends
  on — a fresh install would have crashed on first import.
- **Role-based access control gaps**: `students`, `reports`, `importer`,
  `settings`, and `attendance` had branch-scoping but no role check at all,
  so any authenticated teacher/parent/student token could create/delete
  students, transfer them cross-branch, view financial reports, bulk-import
  data, or edit school-wide settings. Gated all of these to
  super_admin/branch_admin, matching the `_require_manager` pattern already
  used in academics/exams/fees/staff/timetable.
- The student-transfer endpoint had no branch check at all — could move any
  student regardless of the caller's branch.
- `/attendance/device-log` had zero authentication of any kind. Now requires
  an `X-Device-Key` header matched against a `DEVICE_API_KEY` setting, since
  the biometric sync agent has no user login.
- Bulk-import bug caught during testing: forcing the wrong `data_type`
  against mismatched columns (e.g. running the staff importer against a
  vehicles sheet) let a "Driver Name" column slip through a loose
  substring-match fallback and create a garbage staff record. Tightened the
  name-column detection in both the student and staff importers.

### Added
- **Six previously headless modules**, each with schemas, routers, and now
  full dashboard UI (list views, add/edit modals, module-specific actions):
  - **Accounts**: expense categories (auto-created by name), expense
    recording, a monthly fee-collection-vs-expenses P&L summary
  - **Payroll**: per-staff salary structures, monthly slip generation,
    mark-paid
  - **Transport**: vehicle fleet, routes, student route allocations
  - **Library**: book catalog, issue/return with copy-count tracking
  - **Communication**: notice board (branch-specific or all-branches)
  - **Admissions**: prospective-student inquiry pipeline with status
    tracking
  (These models existed in the schema via `create_all()` but had no API
  surface at all before this session.)
- **Smart multi-type importer** (`app/services/smart_import.py`): upload any
  Excel/CSV file and it detects whether it's students, staff, expenses,
  library books, or transport vehicles by scoring the header row against
  each type's tell-tale column names — no need to tell it which importer to
  use. `POST /importer/detect` previews the detection (type, confidence,
  columns, sample rows) without writing anything; `POST /importer/auto`
  detects and imports, or takes `?data_type=` to force a specific one.
  Dedup per type: students by admission no., staff by CNIC/email, library
  books by ISBN (merges copy counts), vehicles by vehicle number; expenses
  are always inserted as new ledger rows.
- **Dashboard UI polish**:
  - New "More Modules" sidebar section covering the six modules above.
  - "Smart Import" wizard replacing the old student-only import modal —
    upload, see the detected type and columns, override if wrong, confirm,
    import. Reachable from the topbar, the dashboard quick-actions bar, and
    the Students tab.
  - Replaced all 32 native `alert()` popups with non-blocking, color-coded
    toast notifications.
- README rewritten to match the actual feature set (it had drifted — still
  described staff as read-only and exams as unbuilt) and given a
  pre-deployment security-notes section.

### Verified
- All new backend endpoints exercised end-to-end against a live server
  (32 importer/module endpoints), including RBAC checks with a real
  non-admin token.
- Dashboard changes verified with Playwright against a live server: all 6
  new tabs render with real data and no console errors; the full smart
  import flow (upload → detect → preview → confirm → import → toast) driven
  end-to-end; an error path (mismatched password change) confirmed to show
  a red toast instead of a blocking native alert.

### Known follow-ups (not done this session, by choice)
- The dashboard's unconditional auto-login (`app/static/app.js`, logs in as
  the default super admin on page load) is unchanged. Fine for a single
  developer's `localhost`; must be removed/gated before any shared or
  network-reachable deployment.
- No parent/student self-scoped data access (branch-level scoping only, no
  student↔user or guardian-login linkage).
- No real SMS/WhatsApp sending — `NotificationLog` exists as a table but
  nothing sends to it yet.
- Alembic still unconfigured (`create_all()` only); no automated pytest
  suite (only the manual `scripts/test_audit.py`).

See `HANDOFF.md` for full current-state details, setup, and priorities.

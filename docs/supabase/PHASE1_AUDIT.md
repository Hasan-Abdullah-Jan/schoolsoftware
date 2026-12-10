# Phase 1 — Audit, architecture and setup plan (Supabase integration)

Status: **audit complete; nothing in Supabase has been created, connected or tested yet.**
Written against `main` at commit `61611f9`.

---

## 1. What the application actually is

| Item | Finding |
|---|---|
| Framework | **Not Next.js.** Python **FastAPI** backend + **vanilla JavaScript ES-module** single-page app (no build step, no React). |
| Entry points | `app/main.py` (FastAPI app), `api/index.py` (Vercel serverless entry), `vercel.json` (routes every request to that function). |
| Database | **SQLite** via SQLAlchemy 2 (`app/db.py`, `app/models.py`). **41 tables, integer primary keys.** |
| API | **154 endpoints** across 16 routers in `app/routers/` (auth, structure, students, staff, admissions, attendance, timetable, homework, exams, fees, finance, comms, insights, admin, office). |
| Frontend | `app/static/index.html`, `app/static/js/core.js` (API client, router, UI kit), `app/static/js/app.js` (shell, login, setup, palette), 14 view modules in `app/static/js/views/`. Hash routes like `#/students/12`. |
| Auth today | Built-in: PBKDF2 password hashes in `users`, HMAC-signed stateless tokens (`app/security.py`), `token_version` for revocation, in-memory login throttle. |
| Roles today | `principal`, `accountant`, `teacher`, `student` (the student login doubles as the family login). No super-admin and no parent role. |
| Registration | **No self-registration.** Accounts are created by the principal (staff logins, student/family logins, printable login slips). First run has a "create school" setup wizard. |
| Permissions | Enforced **server-side** in `app/deps.py` (`Ctx`: role checks, campus scoping, teacher section scoping, student self-scoping) and in each router. The UI also hides links. |
| Tests | `tests/` — 17 API tests (role isolation, money flows, promotion, migrations) plus Playwright page sweeps run during development. |
| Dependencies | `fastapi`, `sqlalchemy`, `python-multipart`, `openpyxl`, `uvicorn`. No JS dependencies (Google Fonts CSS only). |

### Portals (all exist today)
- **Principal**: Today, Insights, Attendance, Leave, Parent messages, Notices, Students, Student records, Admissions, Certificates, Staff, Classes & subjects, Timetable, Homework, Exams, Fees, Finance, Settings (school, fees & grading, campuses & years, users & access, audit log, backup & logins), Promotion.
- **Accountant**: Today, Fees, Finance (cash book, expenses, other income, heads), Students, Student records, Admissions, Messages, Notices, own leave.
- **Teacher**: My day, Attendance, Homework, Marks & results, Timetable, My students, Messages, Notices, Leave, Insights (own classes).
- **Student / family**: Home, Timetable, Homework, Date sheet, Results, Attendance, Fees, Notices, Leave.

## 2. Mock data, local state and browser storage

**The UI does not use mock data.** Every screen reads and writes through the FastAPI API into the database. What *is* not permanent:

| Item | Where | Problem |
|---|---|---|
| Whole database on Vercel | `/tmp/alshams/alshams.db`, auto-filled with the **demo seed** (`app/seed.py`) | Lost on every cold start; each serverless instance has its **own** copy, so writes can "disappear". **This is the main thing Supabase fixes.** |
| Uploaded documents | `data/uploads/` (`/tmp` on Vercel) | Lost on Vercel. → **Supabase Storage** (private bucket). |
| Student photos, school logo | Data URLs inside DB rows | OK functionally; better in Storage later. |
| Backups | `/api/backup` copies the SQLite file | Won't apply to Postgres → replaced by the Phase 8 backup workflow. |
| `localStorage alshams.token` | Session token | Replaced by the Supabase session. |
| `localStorage alshams.campus` | Selected campus | Per-device preference — fine to keep. |
| `localStorage alshams.tpl.*` | Parent-message templates | Per-device convenience — fine (could move to `school_settings`). |
| `localStorage alshams.sent.*` | "Sent" ticks in Parent messages | Per-device, per-day — fine (could become a `message_log` table later). |
| `sessionStorage alshams.slips` | Login slips handed to the print tab | Contains temporary passwords → **removed** with Supabase (no admin-known passwords). |
| `sessionStorage alshams.expired` | "Session ended" banner flag | Fine. |

## 3. Security findings (ranked)

| # | Severity | Finding | Action |
|---|---|---|---|
| S1 | **Critical (on Vercel today)** | If `ALSHAMS_SECRET` is not set on Vercel, tokens are signed with a **predictable** secret (`app/config.py:30`). Anyone who guesses it can forge a principal session. | **You: set `ALSHAMS_SECRET` in Vercel now** (step M0 below). I'll remove the fallback in Phase 2. |
| S2 | High | The public Vercel site shows **one-click demo principal logins**. | Fine for a demo; **never put real data in the current deployment.** Demo mode is switched off once Supabase is connected. |
| S3 | High | Data on Vercel is ephemeral and split across instances (see §2). | Phase 2 (Postgres). |
| S4 | Medium | CSV export (`app/routers/students.py:127-129`) doesn't neutralise cells starting with `= + - @` — a malicious name could become a spreadsheet formula. | Fix in Phase 2. |
| S5 | Medium | Login throttle is in memory, so it resets per serverless instance. | Supabase Auth rate limits + a DB-backed throttle for username login. |
| S6 | Medium | No email verification and no password reset (no email at all). | Supabase Auth (Phase 3). |
| S7 | Medium | Session token is kept in `localStorage`; there is no Content-Security-Policy. | Add strict CSP and security headers; vendor `supabase-js` locally (Phase 3). |
| S8 | Low | Admin-generated temporary passwords for students/families. | Replaced by approval workflow / invite links. |
| S9 | Low | The Google Fonts request leaks visitor IPs to Google. | Optional: self-host the font. |

**Good existing controls to keep:** all authorization is server-side; output is HTML-escaped everywhere (`e()`); voids instead of deletes for money; audit log; parameterised SQL only (SQLAlchemy).

---

## 4. Target architecture (recommended)

```
 Browser / installed PWA (existing UI, unchanged look)
   │  supabase-js (vendored)  → Supabase Auth: email+password, Google, reset, verification
   │  fetch /api/* with the user's Supabase access token
   ▼
 FastAPI on Vercel (existing 154 endpoints = business logic: fees, results, promotion…)
   │  1. verifies the Supabase JWT (JWKS, asymmetric keys)
   │  2. loads profile → role + approval status (pending/rejected/suspended ⇒ 403)
   │  3. opens a transaction AS the user:  SET LOCAL ROLE authenticated + JWT claims
   ▼
 Supabase Postgres  ── Row Level Security on every table (enforced for the API AND for direct PostgREST access)
                     ── SECURITY DEFINER functions for privileged actions (approve, assign role, suspend)
                     ── Storage (private bucket) for documents/photos
```

**Why keep FastAPI instead of moving all logic into the browser + Supabase directly:** the existing features (fee allocation, ranking, cash book, promotion, timetable generator, insights) are real server logic. Rewriting 154 endpoints as browser code + SQL would be a rebuild, which you asked me not to do. With this design:
- **RLS still protects everything.** The backend runs each request *as the logged-in user*, so a bug in Python can't leak another student's data. The publishable key in the browser can't read tables beyond RLS either.
- **The UI stays as-is.** Only the login/registration screens and the new admin panels change.

### Key decisions — my recommendation in **bold**

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Backend | (a) keep FastAPI + RLS-as-user · (b) rewrite to browser + Supabase only | **(a)** |
| D2 | Tenancy | (a) one school per Supabase project · (b) `school_id` on every row | **(a)** — strongest isolation, simpler RLS. Campuses stay as they are. |
| D3 | "teachers" table | (a) keep one `staff` table (teachers, accountant, principal) + a `teachers` **view** · (b) separate tables | **(a)** — no duplicated people; payroll and staff attendance keep working. |
| D4 | Students without email | (a) username login (admission no.) via a secure server-side lookup; admin-created accounts get an internal non-deliverable email · (b) require a real email for every student | **(a)** — most Pakistani students have no email. Families with email can still self-register and use Google. |
| D5 | Local Windows mode (`start.bat`, SQLite) | (a) keep as **demo/training mode** only (no real data) · (b) remove | **(a)** — preserves the feature; production uses Supabase only. |
| D6 | Accountant role | keep (existing feature) alongside Super Admin / Principal / Teacher / Student / Parent (future) | **keep** |

## 5. Database design (Phase 2)

Conventions: `uuid` primary keys (`gen_random_uuid()`), `created_at` / `updated_at timestamptz` (trigger), foreign keys with explicit `on delete` rules, `check` constraints for enums, indexes on every foreign key and filter column, money as `integer` rupees (unchanged), soft states instead of deletes for people and money.

### Required tables → how they map to what exists

| Required table | From existing | Notes |
|---|---|---|
| `school_settings` | `school` | single row; plus `campuses`, `academic_years` (kept) |
| `profiles` | `users` (identity moves to `auth.users`) | `id = auth.users.id`, `username` (unique, `citext`, validated), `full_name`, `status` (pending/active/rejected/suspended), links to `student_id`/`staff_id` |
| `user_roles` | `users.role` | `(user_id, role)`; roles: `super_admin, principal, accountant, teacher, student, parent`; only changeable by privileged functions |
| `registration_requests` | *new* | requested type, admission/employee no., status, reviewer, decision note, timestamps |
| `students` | `students` + `guardians` (kept) | unchanged fields, UUID ids |
| `teachers` | `staff` (table) + `teachers` (view) | see D3 |
| `classes`, `sections`, `subjects` | same | + `class_subjects`, `periods` kept |
| `teacher_assignments` | `teaching_assignments` | `(section_id, subject_id, staff_id, academic_year_id)` |
| `student_enrollments` | `enrollments` | one row per student per academic year — history is never overwritten |
| `attendance` | `attendance` (+ `staff_attendance` kept) | unique `(student_id, date)`; `client_op_id` for offline idempotency |
| `timetable` | `timetable` | |
| `exams`, `marks` | `exams`, `exam_subjects`, `marks`, `exam_remarks` | |
| `assignments` | `homework` | + optional attachment (Storage) |
| `assignment_submissions` | `homework_checks` | + student submission text/file, submitted_at, teacher status/remark |
| `announcements` | `announcements` (+ `announcement_reads`) | |
| `notifications` | *new* | per-user in-app notifications (approval result, results published, fee due…) |
| `audit_logs` | `audit_log` | append-only (no update/delete grants) |

**All other existing tables are kept** (fees, invoices, payments, expenses, payroll, admissions, leave, events, certificates, cash book, documents…) so no feature is lost. Phase 2 adds `sync_operations` (offline idempotency) and `login_attempts` (username-login throttle).

## 6. Security model (Phases 3–5)

- **Identity** = Supabase Auth (`auth.users`). **Authority** = our `profiles.status` + `user_roles`, which **only** privileged SQL functions can change. Nothing the browser sends (role, status, school, student id) is trusted.
- **Registration**: sign up (email+password or Google) → a trigger creates `profiles(status='pending')` + `registration_requests(pending)`. A pending, rejected or suspended user gets **403 from every API endpoint** except "my registration status", and **zero rows from RLS**.
- **Approval**: `approve_registration(request_id, role, student_id | staff_id, sections…)` — `SECURITY DEFINER`, checks the caller is super_admin/principal, refuses self-approval and refuses granting `super_admin`/`principal` unless the caller is super_admin, writes `audit_logs`.
- **Self-promotion is impossible**: users have no `insert/update` grant on `user_roles`; their `profiles` update policy allows only harmless columns (`full_name`, avatar) via a column-level grant.
- **Username uniqueness**: `citext` unique index + format check (`^[a-z0-9._]{3,30}$`); claimed in the same transaction as the profile insert (race-safe).
- **Username login**: `POST /api/auth/username-login` (server-side) looks up the email with a privileged query, calls Supabase Auth's password grant, returns only the session or a generic "username or password is wrong". Throttled per username and per IP in the DB. **No endpoint ever returns an email for a username.**
- **Google**: sign-in creates an identity only. The user still lands on "pending approval" until an admin links them to a student/staff record. **Account linking risk**: Supabase links identities with the same *verified* email, so **email confirmation must stay ON** for email/password sign-ups (prevents someone pre-registering your email). Documented in the setup steps.
- **RLS**: enabled on every table (deny by default). Helper functions in a private schema (`private.current_role()`, `private.is_active()`, `private.teacher_section_ids()`, `private.student_id()`), `SECURITY DEFINER`, `STABLE`, fixed `search_path`, wrapped as `(select …)` in policies for performance.
  - Super Admin / Principal: all rows (campus-scoped if the user is bound to a campus).
  - Accountant: fees/finance/students (no medical notes column — via a view).
  - Teacher: rows whose `section_id` is in their current-year assignments; marks only for subjects they teach.
  - Student: rows where `student_id = own`; published exams only.
  - Parent (future): rows for linked children via `guardian_links`.
- **Tests (Phase 5)**: a pytest suite that connects to a real Postgres as `anon`/`authenticated` with forged and real JWT claims and proves: no cross-student reads, no teacher access to unrelated sections, no self role change, pending users see nothing, ID tampering returns nothing.

## 7. Offline (Phase 7)
- Installable PWA (manifest + service worker) caching the app shell.
- IndexedDB stores: cached roster per class, and a **sync queue** of operations `{op_id (uuid), type, payload, base_updated_at, status, attempts}`.
- **Offline-safe**: marking attendance (priority), drafting homework/notices, viewing cached timetable/roster. **Online-only**: fees & receipts (money must not be double-posted), approvals, results publishing, promotion, settings.
- Server: `sync_operations(op_id primary key)` makes replays idempotent; attendance writes carry `base_updated_at` — if the server row changed since, the op is marked **conflict** and shown to the teacher instead of overwriting.

## 8. Backups (Phase 8)
- The **Free plan does not give you downloadable managed backups**; Pro gives daily backups (7-day retention) and paid Point-in-Time Recovery. Don't rely on either alone.
- Plan: nightly GitHub Action runs `pg_dump` (via `supabase db dump`) using a read-only backup role → encrypts with `age` → stores off-site (GitHub artifact short-term + your Google Drive/S3/R2 long-term), retention 7 daily / 4 weekly / 12 monthly.
- Monthly **restore test** into a scratch database, with a checklist. Documented restore procedure.
- Note: Free projects **pause after ~7 days of inactivity**.

## 9. Environments and variables

Two Supabase projects: **`alshams-dev`** (Vercel *Preview* + local) and **`alshams-prod`** (Vercel *Production*). The Free plan allows 2 active projects.

| Variable | Where | Secret? | Purpose |
|---|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Vercel (Prod & Preview, different values) | no | `https://<ref>.supabase.co` — sent to the browser via `/api/config` (this app has no Next.js build; the name is kept for compatibility with Vercel's Supabase integration) |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Vercel | no (public by design) | the **publishable** key (`sb_publishable_…`) or legacy anon key |
| `SUPABASE_SECRET_KEY` | Vercel only | **YES** | `sb_secret_…` — server-only, for admin auth operations (create/disable users). Never in the browser, never in Git. |
| `DATABASE_URL` | Vercel only | **YES** | Supavisor **transaction pooler** URL (port 6543) for the dedicated `app_backend` role |
| `ALSHAMS_SECRET` | Vercel | **YES** | needed until the old auth is retired (S1) |
| `ALSHAMS_ENV` | Vercel | no | `production` / `preview` / `development` |

## 10. What I can and cannot do from here (verified)
- I **can**: write migrations, backend and frontend code, tests; run Postgres locally to test migrations and RLS; push to GitHub; open PRs.
- I **cannot**: access your Supabase project (no connected Supabase tool; I won't ask you to paste the secret key or database password into chat), or your Vercel project (the Vercel connector in this session belongs to a different account and does not show `schoolsoftware`). So **applying migrations, setting variables and configuring Google are your dashboard steps**, with exact instructions below. I will not report any of them as done until you confirm, ideally with a screenshot or the result of a check query I give you.

---

## 11. Manual steps (exact)

### M0 — now, 2 minutes (closes S1)
1. Vercel → your project → **Settings → Environment Variables** → **Add**: name `ALSHAMS_SECRET`, value = a long random string (e.g. from https://www.uuidgenerator.net — paste two UUIDs together), environments: Production + Preview → Save.
2. **Deployments → ⋯ → Redeploy.**

### M1 — create the two Supabase projects (before Phase 2 can be applied)
1. https://supabase.com/dashboard → **New project** → name `alshams-dev`, choose a strong **database password** (save it in a password manager), region **closest to Pakistan** (e.g. Mumbai `ap-south-1` or Singapore). Repeat for `alshams-prod` (or keep your existing project as prod).
2. In each project: **Authentication → Sign In / Providers → Email**: keep **Confirm email = ON**. **Authentication → Policies/Settings**: minimum password length **10**.
3. **Project Settings → API Keys**: note the **publishable key** (safe) — you'll paste it into Vercel only, not into chat. Leave the **secret key** where it is until Phase 3.

### M2 — apply migrations (after Phase 2 is delivered)
Two options; I'll give exact commands with the delivery:
- **Dashboard** (no install): **SQL Editor → New query →** paste each file from `supabase/migrations/` in order → **Run**.
- **CLI** (recommended, repeatable): install the Supabase CLI, then `supabase login`, `supabase link --project-ref <ref>`, `supabase db push`. I will first give you a **dry run** (`supabase db push --dry-run`) and no destructive statement will run on prod without your explicit OK.

### M3 — first Super Admin (Phase 4; procedure preview)
1. Supabase → **Authentication → Users → Add user → Create new user**: your email + strong password, tick **Auto confirm**.
2. **SQL Editor** (runs as the database owner, which only you have): `select private.bootstrap_super_admin('you@example.com');`
3. The function succeeds **only if no super admin exists yet**, is not callable by `anon`/`authenticated`, and writes an audit entry. After that, all further privileged accounts are created from the app's User management panel.

### M4 — Google sign-in (only when we reach Phase 3c; not needed before)
1. https://console.cloud.google.com → create project `AlShams School OS`.
2. **APIs & Services → OAuth consent screen** → User type **External** → app name, support email, developer email → **Authorized domains**: `supabase.co` and your Vercel domain (e.g. `vercel.app` or your own domain) → scopes: `openid`, `email`, `profile` (nothing else) → Save. Add yourself as a **Test user** while in Testing; **Publish** when ready.
3. **Credentials → Create credentials → OAuth client ID** → type **Web application** →
   - **Authorized JavaScript origins**: `https://<your-production-domain>`, `http://localhost:8000`
   - **Authorized redirect URIs**: `https://<project-ref>.supabase.co/auth/v1/callback` (one per Supabase project: dev and prod)
   → Create → copy **Client ID** and **Client secret**.
4. Supabase → **Authentication → Sign In / Providers → Google** → enable → paste Client ID + secret → Save.
5. Supabase → **Authentication → URL Configuration**: **Site URL** = `https://<your-production-domain>`; **Redirect URLs**: `https://<your-production-domain>/**`, `https://*-<your-vercel-team>.vercel.app/**` (previews, dev project only), `http://localhost:8000/**`.
This works on mobile and desktop browsers (standard redirect flow; no pop-ups).

### M5 — Vercel variables (after Phase 3 code is merged)
Set the table in §9 for **Production** (prod project) and **Preview** (dev project) separately, then redeploy.

---

## 12. Phase plan and acceptance checks

| Phase | Deliverable | I verify | You do |
|---|---|---|---|
| 2 ✅ | `supabase/migrations/*.sql` (schema, UUIDs, constraints, indexes, academic-year history, deny-all RLS baseline); dashboard bundle + verification script; S1 + S4 fixes. *(The FastAPI→Postgres data layer moved to Phase 6, where each screen is switched over and re-tested.)* | migrations + 17 rule/lock-down tests on local Postgres 16 | M1 ✅, M2 on **dev** (see `PHASE2_APPLY.md`) |
| 3 | Supabase Auth in the UI (sign up, login, logout, reset, verify, Google button), registration requests, username login, JWT verification in FastAPI, pending-user lockout | auth flows against the **dev** project once you've done M1/M5 (I can only test locally until then) | M4 (Google), M5 |
| 4 | bootstrap function + **User management panel** (approve/reject/suspend/reactivate/assign roles/link student or staff/assign classes) | bootstrap can't be re-run; self-promotion blocked | M3 |
| 5 | RLS policies on every table + direct-access test suite | forged/real JWT tests via PostgREST-equivalent SQL | — |
| 6 | All existing screens running on Supabase data; Storage for documents/photos; notifications; student assignment submissions | full regression suite + browser sweep for every role | — |
| 7 | PWA + IndexedDB offline attendance with sync queue | offline/replay/duplicate/conflict tests | — |
| 8 | Backup GitHub Action, encryption, retention, restore runbook | a backup + restore round-trip on dev | add backup secrets to GitHub |
| 9 | Deployment, environment and operations guides; end-to-end tests with four separate accounts | E2E on dev with fake data | promote to prod after your review |

Production-ready will only be declared after RLS tests, a backup **and** restore round-trip, and offline sync tests have all passed on the dev project.

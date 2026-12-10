# Phase 2 — Apply the database to your Supabase development project

**Project:** `alshamsmediawork-collab` (development) · `https://kljpfdxhgoygeiqaztbz.supabase.co` · region Tokyo

## What this does (and doesn't)
- Creates **47 empty tables**, one view (`teachers`), rules and indexes in your **development** project.
- Adds **no data**, and changes **nothing** in Vercel, GitHub or the live website. The app doesn't use Supabase yet; that starts in Phase 3.
- **No destructive statements.** The script contains no `drop`, `delete` or `truncate`; it only *creates* things.
- **All-or-nothing:** the whole script runs in one transaction. If anything fails, nothing is kept and you can simply tell me the error.
- **Locked by default:** every table has Row Level Security ON and the public browser key gets **no access** to anything. Access rules for each role arrive in Phase 5.

## Steps (about 3 minutes, no installs)
1. Open https://supabase.com/dashboard and click **alshamsmediawork-collab**.
2. Left sidebar → **SQL Editor** → **+ New query** (or "New SQL snippet").
3. In GitHub, open **`supabase/apply_all_migrations.sql`** — on `main` once the Phase 2 pull request is merged, or on the branch `claude/zen-cray-4r5z70` before that → click **Raw** → select all (Ctrl+A) → copy (Ctrl+C).
4. Paste it into the SQL Editor (Ctrl+V) → click **Run** (or Ctrl+Enter).
   - Supabase may warn that the query contains operations that change the database / "destructive operations" or that it is long — that's expected for creating tables. Confirm to run.
5. Expected result: **"Success. No rows returned."**
6. Verify: **+ New query** again → paste the contents of **`supabase/checks/verify_phase2.sql`** → **Run**.
   You should see **8 rows, all `PASS`**. Copy that result table back to me (or send a screenshot).
7. Optional look: left sidebar → **Table Editor** shows the new tables (all empty). Supabase may label them "RLS enabled" — that's correct.

### If something goes wrong
- **An error appears in step 4**: nothing was saved (one transaction). Copy the error text to me. Don't try to fix it by hand.
- **You ran it twice**: the second run fails with "already exists" and changes nothing. That's fine.
- **Any `FAIL` in step 6**: send me the table; don't change anything manually.

## Later: the command-line way (not needed now)
Once you're comfortable, the Supabase CLI applies the same files from `supabase/migrations/` and keeps track of which ones ran:
```bash
npx supabase login
npx supabase link --project-ref kljpfdxhgoygeiqaztbz
npx supabase db push --dry-run      # shows what WOULD run — review it first
npx supabase db push
```
If you already used the SQL Editor method, don't run `db push` on the same project without telling me first. The CLI doesn't know the editor already created the tables, so I'll give you the one-time command that records them as applied.

## For production later
Use the same files on the production project, after the dev project has passed every phase. For production, choose **Mumbai or Singapore** as the region: Tokyo adds noticeable delay from Pakistan. Development in Tokyo is fine.

## What is in the database (summary)
| Area | Tables |
|---|---|
| School | `school_settings`, `campuses`, `academic_years` (no overlaps, one current), `classes`, `sections`, `subjects`, `class_subjects`, `periods` |
| People | `staff` (+ `teachers` view), `guardians`, `students`, `student_notes`, `documents`, `applications` |
| Accounts | `profiles` (linked to Supabase Auth users; status pending/active/rejected/suspended), `user_roles`, `registration_requests` |
| Academics | `student_enrollments` (one per student per year — history kept), `teacher_assignments` (per year), `timetable` (DB blocks teacher clashes), `attendance` (+ `staff_attendance`), `leave_requests`, `events`, `assignments`, `assignment_submissions`, `exams`, `exam_subjects`, `marks` (DB blocks marks above total or after publishing), `exam_remarks` |
| Money | `fee_heads`, `invoices` (one per student per month), `invoice_lines`, `payments` (void, never delete), `account_heads`, `expenses`, `other_income`, `payslips`, `cash_transfers`, `certificates`, `document_counters` (race-safe receipt numbers) |
| System | `announcements`, `announcement_reads`, `notifications`, `audit_logs` (append-only), `sync_operations` (offline replay protection), `login_attempts` |

## How it was tested (here, not on your project)
- `tests/db/` creates a throwaway PostgreSQL 16 server and imitates Supabase, including Supabase's default "open" grants for new tables. It then applies the migrations and checks 17 things: every required table exists, every table has RLS on, the browser roles can't read or write anything (including tables created later), the server role still works, years can't overlap, enrollment history is kept, teacher double-booking, duplicate attendance, marks above total or after publishing, double-billing, overpayment, sequential receipt numbers, the append-only audit log, username rules, one pending registration, and the dashboard bundle being all-or-nothing.
- A control test confirmed that **without** these migrations the browser role *can* read a new table, so the lock-down tests are meaningful.
- **Not yet verified on your real Supabase project.** That happens when you run step 6 and send me the result.

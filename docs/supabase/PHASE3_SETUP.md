# Phase 3 + 4 — Turn on Supabase sign-in, approvals and the first admin

**Project:** `alshamsmediawork-collab` · `https://kljpfdxhgoygeiqaztbz.supabase.co` (development)

## What you get
- Sign in with **email or username** + password, **Create account** (student/family or teacher), **Forgot password**, email confirmation. **Continue with Google** appears automatically once you enable Google (optional, step 7).
- Every new account is **pending** until an admin approves it in **Settings → Users & access**. Pending, rejected and suspended users see an "Your account" screen and get *nothing* from the school API.
- Admins approve with a role (student, teacher, accountant; a super admin can also make principals). For students the admission number is required: the dialog checks it against your records ("✓ Ali Hassan · Grade 5 A").
- Suspend / reactivate / change role. No one can change their own account; principals can't touch principals or super admins; the last super admin can't be removed.

> ⚠️ **Until Phase 6 the school data in the portals is still the demo school** (stored temporarily on Vercel and reset on restart). Sign-in, approvals and accounts are real and permanent in Supabase. **Don't enter real student data yet.** To test a student account, use a demo admission number such as `2026-0001`.

## Steps (about 15 minutes)

### 1 · Apply the database change
Supabase → **SQL Editor → New query** → paste **`supabase/apply_phase3_accounts.sql`** (GitHub → file → **Raw** → copy all) → **Run** → "Success".
Then run **`supabase/checks/verify_phase3.sql`**: rows 1–5 should be **PASS**, and row 7 **FAIL** until step 2.

### 2 · Give the server its own database login
The app uses a restricted database user, `app_backend`, which can only call the approval-checked functions.
1. Make a strong password of **letters and numbers only** (no symbols, so it's safe inside a URL), e.g. two UUIDs from https://www.uuidgenerator.net with the dashes removed. Save it in your password manager.
2. SQL Editor → New query → run (with your password):
   ```sql
   alter role app_backend with login password 'PASTE-YOUR-PASSWORD-HERE';
   ```
   Then re-run `verify_phase3.sql` → row 7 is now **PASS**.
   Don't save this query as a snippet and don't send it to anyone.

### 3 · Build the connection string (keep it secret)
1. Supabase → top bar **Connect** → **Transaction pooler** (port **6543**) → copy the URI. It looks like
   `postgresql://postgres.kljpfdxhgoygeiqaztbz:[YOUR-PASSWORD]@aws-…pooler.supabase.com:6543/postgres`
2. Change the user part **`postgres.kljpfdxhgoygeiqaztbz`** to **`app_backend.kljpfdxhgoygeiqaztbz`**, and put your app_backend password in place of `[YOUR-PASSWORD]`.
   Result: `postgresql://app_backend.kljpfdxhgoygeiqaztbz:YOURPASSWORD@aws-…pooler.supabase.com:6543/postgres`
   (Use the *pooler* string, not "Direct connection" — Vercel can't reach the direct one.)

### 4 · Vercel environment variables
Vercel → project → **Settings → Environment Variables** → add each one for **Production** and **Preview**:

| Name | Value | Secret? |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | `https://kljpfdxhgoygeiqaztbz.supabase.co` | no |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase → **Project Settings → API Keys** → the **Publishable key** (`sb_publishable_…`) | no (public by design) |
| `SUPABASE_DB_URL` | the string from step 3 | **YES** — never in GitHub or chat |

Keep `ALSHAMS_SECRET` as it is. **Never** add the Supabase *secret* or *service_role* key to Vercel for this phase — it isn't needed.

### 5 · Supabase redirect URLs (for confirmation, reset and Google links)
Supabase → **Authentication → URL Configuration**:
- **Site URL**: your Vercel production address, e.g. `https://schoolsoftware.vercel.app`
- **Redirect URLs → Add URL**: `https://schoolsoftware.vercel.app/**` (your real domain) and `http://localhost:8000/**`
→ Save.

### 6 · Merge, deploy, create the first Super Admin
1. Merge the Phase 3 pull request → Vercel deploys (or **Redeploy**). The login page now shows **Sign in / Create account**.
2. Supabase → **Authentication → Users → Add user → Create new user** → your email + a strong password → tick **Auto Confirm User** → Create.
3. SQL Editor → run:
   ```sql
   select private.bootstrap_super_admin('your@email.com');
   ```
   → "Super admin ready: your@email.com". It works **once**: after a super admin exists it refuses, and the website can't call it at all.
4. Sign in on the website with that email → you land in the principal portal with **Users & approvals** in the sidebar.

### 7 · Google sign-in (optional, any time)
Follow §11 M4 in `PHASE1_AUDIT.md`. Callback URL to paste in Google Cloud: `https://kljpfdxhgoygeiqaztbz.supabase.co/auth/v1/callback`. The Google button appears on its own once the provider is enabled. Google users still need approval.

## Test checklist (use made-up people, not real students)
1. Open the site in a private window → **Create account** → student, any name, username, admission no. `2026-0001`, **your own email** → "Check your email".
   *Supabase's built-in email only delivers to members of your Supabase team and only a few per hour. Use your own address (or add testers as team members) until we connect a proper email service.*
2. Click the link in the email → you land on **"Waiting for approval"**.
3. In your admin window → **Users & approvals** (badge shows 1) → **Approve** as Student → the dialog shows ✓ and the demo student's name.
4. Back in the private window → **Check again** → the student portal opens.
5. Admin → **All accounts** → **Suspend** → the student window locks within ~20 seconds.
6. Sign in with the **username** instead of the email → works. Wrong password → "That username and password don't match."
7. **Forgot password?** → email → link → set a new password.

Send me the two check results (Phase 2 and Phase 3) and tell me which test steps passed or failed — with a screenshot of anything unexpected.

## What was tested here (not on your project)
- 15 database tests of the approval rules on PostgreSQL 16 (role injection at sign-up, self-approval, principal limits, last super admin, bootstrap once, browser roles blocked, throttle).
- 7 backend tests: FastAPI ⇄ PostgreSQL as `app_backend`, ES256 tokens like your project; forged/expired/wrong-audience/`alg:none`/HS256 tokens rejected; pending/suspended/unlinked users blocked; ID tampering refused; username login never reveals emails and locks after 8 failures.
- A 14-step browser test with a local stand-in for Supabase Auth: sign-up → pending → username login → admin approval with record check → student portal → API refuses cross-access → suspension.
- The full previous suite (local mode) still passes: 58 automated tests + every page for every role.
- **Not yet verified on your real project or on Vercel** — that's the checklist above.

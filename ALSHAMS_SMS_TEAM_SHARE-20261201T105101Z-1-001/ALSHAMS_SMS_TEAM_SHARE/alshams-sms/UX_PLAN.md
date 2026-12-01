# Ease-of-use plan (2026-11-04)

Goal: make the dashboard easy for office staff (admin, cashier, teachers) with modest computer
skills. Speed fixes are done (see CHANGELOG 2026-11-04); this is the remaining "hard to use" list.
Line numbers refer to `app/static/` as of that date.

## Quick wins (do first)

1. ✅ **DONE (mostly)** — **Clear error messages.** *(Still open: a "Try again" row inside each table that fails to load.)* About 18 `loadX()` functions only `console.error`. Staff see an
   empty table and think the data is gone. Add `showLoadError(tbody, colspan, retryFn)` and
   show a plain "Could not load. [Try again]" row. In `api()` (app.js:17), translate 422 arrays,
   network failures and 403s into plain sentences. Add the missing `.toast-warning` CSS.
2. ✅ **DONE 2026-11-04** — **Stop double payments.** The payment modal never disables its submit button, so a
   double-click can record two payments. Add a `withBusy(button, fn)` helper and use it on
   every modal submit. Show the student's name, class, month and balance at the top of the
   payment modal.
3. ✅ **DONE** — **Don't lose half-filled forms.** A click outside a modal wipes the ~20-field admission
   form (app.js:424). Unsaved attendance marks are also lost on a class, date or tab change.
   Ask "Close without saving?" only when the user has typed something.
4. ✅ **DONE** — **Shorter admission form.** Keep 6 fields on top: Name, Father, Phone, Class/Section,
   Gender, Monthly fee. Put the rest under "More details (optional)". Remove the hardcoded
   5000 fee defaults and the hardcoded "2025-2026" session.
5. ✅ **DONE** — **Plain labels.** For example, "Admissions" becomes "Inquiries", "Fee Heads" becomes
   "Fee Types", "Smart Import" becomes "Import from Excel", "Record Fee Payment" becomes
   "Receive Fee", and statuses show as friendly words.
6. ✅ **DONE** — **Home = today's work.** Make 5 big tiles: Receive Fee (a focused input: type the
   admission or voucher number, press Enter, pay), Find Student, Admit Student, Mark
   Attendance, Print Vouchers. Keep 3 clickable money cards. Add a "Today" panel, e.g.
   "Vouchers for November not generated yet [Generate]".
7. ✅ **DONE** — **Top search shows results in place.** Show a dropdown of matches with [Profile]
   [Receive Fee] [Print Voucher] buttons, instead of jumping to the Students page on every
   keystroke.
8. ✅ **DONE** — **Loading and empty states.** Show a "Loading…" row while data loads, and empty states
   with a next-step button. Default the voucher filter to the current month and year (the
   year is hardcoded as 2026 now).

## Bigger changes

9. ◐ **Grouping DONE; role-based hiding still open** — **Group the sidebar and hide items by role.** Collapse the 18 flat items into Daily Work /
   Academics / Money / Office / Settings. Call `/auth/me` (it exists but is never used) and
   hide what each role doesn't use. Teachers and cashiers then see only 4–6 items.
10. ◐ **Bigger text DONE; small-screen layout still open** — **Bigger text and small-screen layout.** Base text 15px, a collapsible sidebar below
    1100px, a drawer on phones, and fixes for the `minmax(460px)` grids that overflow.
11. **Urdu.** Phase 1: an Urdu font plus bilingual labels on the Home tiles and the main
    buttons. Phase 2: a full English/اردو toggle with RTL.
12. **First-run checklist and a better student profile.** Setup steps on Home (classes →
    fee types → students → vouchers). Add [Receive Fee] [Print Voucher] buttons in the
    student profile header.

Suggested order: 1, 2, 3, 5, then 4, 6, 7, 8, then 9, then 10–12.

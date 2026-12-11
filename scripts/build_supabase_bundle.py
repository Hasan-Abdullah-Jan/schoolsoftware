"""Build supabase/apply_all_migrations.sql — every migration in order inside ONE transaction,
for pasting into the Supabase SQL Editor (all-or-nothing: if any statement fails, nothing is kept).

    python scripts/build_supabase_bundle.py           # write the file
    python scripts/build_supabase_bundle.py --check   # fail if the file is out of date
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "supabase" / "migrations"
OUT = ROOT / "supabase" / "apply_all_migrations.sql"


def build() -> str:
    parts = [
        "-- GENERATED FILE — do not edit. Rebuild with: python scripts/build_supabase_bundle.py\n"
        "-- Applies every migration in supabase/migrations/ in order, inside ONE transaction.\n"
        "-- For a NEW, EMPTY Supabase project only. If anything fails, nothing is changed.\n\n"
        "begin;\n"
    ]
    for f in sorted(MIGRATIONS.glob("*.sql")):
        parts.append(f"\n-- >>> {f.name}\n{f.read_text().strip()}\n")
    parts.append("\ncommit;\n")
    return "".join(parts)


# Step bundles for projects that already applied earlier migrations (SQL Editor users).
STEPS = {"apply_phase3_accounts.sql": "20261212000008_auth_accounts.sql"}


def build_step(migration: str) -> str:
    f = MIGRATIONS / migration
    return ("-- GENERATED FILE — do not edit. Rebuild with: python scripts/build_supabase_bundle.py\n"
            f"-- Applies ONLY {migration} in one transaction, for a project that already has the earlier migrations.\n"
            "-- If anything fails, nothing is changed.\n\nbegin;\n\n" + f.read_text().strip() + "\n\ncommit;\n")


def outputs() -> dict:
    out = {OUT: build()}
    for name, mig in STEPS.items():
        out[ROOT / "supabase" / name] = build_step(mig)
    return out


if __name__ == "__main__":
    files = outputs()
    if "--check" in sys.argv:
        stale = [p.name for p, t in files.items() if not p.exists() or p.read_text() != t]
        print("up to date" if not stale else f"OUT OF DATE: {stale} — run: python scripts/build_supabase_bundle.py")
        sys.exit(1 if stale else 0)
    for p, t in files.items():
        p.write_text(t)
        print(f"wrote {p.relative_to(ROOT)}")

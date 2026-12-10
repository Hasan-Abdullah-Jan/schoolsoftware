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


if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text() == text
        print("up to date" if ok else "OUT OF DATE — run: python scripts/build_supabase_bundle.py")
        sys.exit(0 if ok else 1)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")

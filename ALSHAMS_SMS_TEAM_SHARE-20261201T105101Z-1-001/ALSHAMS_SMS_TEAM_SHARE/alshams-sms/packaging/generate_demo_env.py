"""
Writes a fresh .env for a packaged demo build, with randomly generated keys.
Not reused anywhere else -- each build gets its own, and none of this is
committed to git.

Usage: python generate_demo_env.py <output_path>
"""
import secrets
import sys

if len(sys.argv) != 2:
    print("Usage: generate_demo_env.py <output_path>")
    sys.exit(1)

content = f"""ENVIRONMENT=development
DATABASE_URL=sqlite:///./alshams.db
SECRET_KEY={secrets.token_urlsafe(48)}
ACCESS_TOKEN_EXPIRE_MINUTES=720
DEVICE_API_KEY={secrets.token_urlsafe(48)}
"""

with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.write(content)

print(f"Wrote {sys.argv[1]}")

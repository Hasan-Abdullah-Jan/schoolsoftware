# Running AlShams School OS on Cloudflare (free plan)

## How it is built
- **Web app** (`app/static`) is served as Cloudflare static assets — free, no Python runs.
- **`/api/*`** goes to a tiny Python Worker (`cloudflare/worker/entry.py`) that forwards each
  request to one **Durable Object** called `School`.
- `School` runs the same FastAPI app as the local version. Its SQLite database is kept in
  memory and saved to the Durable Object's durable storage after every change (only the
  changed 768 KB parts are rewritten). The reply is only sent after the save is confirmed.
- Uploaded documents are stored in the same durable storage.
- `npx wrangler deploy` (what Workers Builds runs) first runs `scripts/cf_build.py`, which
  copies the web app to `public/`, copies the Python package next to the Worker, and installs
  the Python packages with `pywrangler sync`.

## Secrets (Worker → Settings → Variables and secrets → type "Secret")
| Name | What |
| --- | --- |
| `ALSHAMS_SECRET` | long random text; signs logins. Without it everyone is signed out whenever the Worker restarts. |
| `SETUP_CODE` | any code you choose; needed once in the first-run wizard so nobody else can claim the school. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | from Google Cloud Console (OAuth client, type Web application). Leave out to hide the Google button. |
| `PUBLIC_URL` (optional) | e.g. `https://school.example.pk` if you add a custom domain. |

Google redirect URI to register: `https://alshamsschoolsoftware.<your-subdomain>.workers.dev/api/auth/google/callback`

## Who gets in with Google
- Google never grants access by itself. A Google account must be linked to a school account
  (which carries the role, campus and profile).
- A staff account whose login is exactly the Google-verified email links automatically
  (so the principal can use Google right after setup).
- Anyone else lands in **Settings → Users & access → Access requests**; the principal links
  them to an existing account or rejects them. Unlinking signs that Google session out.

## Limits to know
- Free plan: 100,000 API requests/day and 100,000 stored rows written/day — far more than a
  single school uses (each save writes only the changed parts).
- The database lives in memory (128 MB per Worker), so keep it under roughly 40 MB. Photos
  are resized in the browser; documents are stored outside the database.
- Backups: Settings → Backup & logins → Download backup (the database file). Take one weekly.

## Tested
Locally in Cloudflare's own runtime (`wrangler dev`, workerd + Pyodide): first-run setup with
setup code, login, classes, admissions, 3 MB document upload/download, backup, Google start
redirect, demo load (3 s), **data and documents still there after a full restart**, and a
browser pass over every page for all four roles with no errors. Not yet tested on the live
Cloudflare account or with a real Google client.

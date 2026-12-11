"""Where uploaded files (student documents) are kept.

Locally they are plain files in the data folder. On Cloudflare the Durable Object installs
a store backed by its own durable storage (see cloudflare/worker/entry.py), so uploads
survive restarts without making the main database file large."""
from app.config import UPLOAD_DIR


class FileStore:
    def put(self, name: str, data: bytes) -> None:
        (UPLOAD_DIR / name).write_bytes(data)

    def get(self, name: str) -> bytes | None:
        f = UPLOAD_DIR / name
        return f.read_bytes() if f.is_file() else None

    def delete(self, name: str) -> None:
        (UPLOAD_DIR / name).unlink(missing_ok=True)


store = FileStore()


def use(new_store) -> None:
    global store
    store = new_store


def current():
    return store

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DB_PATH, ON_CLOUDFLARE

# Set whenever a transaction commits. The Cloudflare Durable Object checks it after each
# request and only then copies the database to durable storage.
CHANGES = {"dirty": False}


class Base(DeclarativeBase):
    pass


def make_engine(path=DB_PATH):
    engine = create_engine(
        f"sqlite:///{path}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        # WAL needs shared memory, which WebAssembly lacks; one writer at a time is fine there.
        cur.execute("PRAGMA journal_mode=DELETE" if ON_CLOUDFLARE else "PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

    @event.listens_for(engine, "commit")
    def _committed(_conn):
        CHANGES["dirty"] = True

    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(bind=None):
    """Create missing tables, then add any new columns to existing tables so a school's
    database from an older version upgrades itself in place (SQLite ADD COLUMN only)."""
    from sqlalchemy import inspect, text
    from app import models  # noqa: F401  (register tables)
    eng = bind or engine
    Base.metadata.create_all(bind=eng)
    insp = inspect(eng)
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(dialect=eng.dialect)
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                if isinstance(default, bool):
                    default = int(default)
                dflt = f" DEFAULT {default!r}" if isinstance(default, (int, float, str)) else ""
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}{dflt}'))
                if col.unique:   # SQLite can't add a UNIQUE column, so enforce it with an index
                    conn.execute(text(f'CREATE UNIQUE INDEX IF NOT EXISTS "ux_{table.name}_{col.name}" '
                                      f'ON "{table.name}" ("{col.name}")'))

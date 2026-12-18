from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from . import config

_sqlite = config.DATABASE_URL.startswith("sqlite")
# prepare_threshold=None: compatível com o agrupador de conexões dos bancos gratuitos (Neon, Supabase)
engine = create_engine(
    config.DATABASE_URL, pool_pre_ping=True,
    connect_args={"check_same_thread": False, "timeout": 30} if _sqlite else {"connect_timeout": 15, "prepare_threshold": None},
    **({} if _sqlite else {"pool_size": 5, "max_overflow": 5, "pool_recycle": 240}),
)
if _sqlite:
    @event.listens_for(engine, "connect")
    def _pragma(con, _):
        c = con.cursor()
        for p in (("journal_mode=MEMORY",) if config.ARTIFACT else ("journal_mode=WAL",)) + ("foreign_keys=ON", "synchronous=NORMAL", "busy_timeout=30000"):
            c.execute(f"PRAGMA {p}")
        c.close()

Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    """UTC sem fuso: o mesmo formato no SQLite e no PostgreSQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_db():
    s = Session()
    try:
        yield s
    finally:
        s.close()


@contextmanager
def session():
    s = Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def js(v):
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds") + "Z"
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


HIDDEN = {"password_hash", "key_enc", "token_enc", "token_hash", "data_blob"}


def row(o, *only, **extra):
    cols = only or [c.key for c in o.__mapper__.column_attrs if c.key not in HIDDEN]
    return {**{c: js(getattr(o, c)) for c in cols}, **extra}

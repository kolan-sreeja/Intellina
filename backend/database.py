from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
import config

connect_args = {"check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(config.DATABASE_URL, connect_args=connect_args)


@event.listens_for(engine, "connect")
def _fk_pragma(dbapi_conn, _):
    if config.DATABASE_URL.startswith("sqlite"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    import models  # noqa: F401  (register tables)
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    config.CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)

import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

# For development you can point this at SQLite with:
#   DATABASE_URL=sqlite:///./timetable.db
# For production, use Postgres:
#   DATABASE_URL=postgresql://user:password@localhost:5432/timetable
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./timetable.db")
IS_SQLITE = DATABASE_URL.startswith("sqlite")

connect_args = {"check_same_thread": False} if IS_SQLITE else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

if IS_SQLITE:
    # 1. SQLite ignores foreign keys unless asked, which let deleted teachers /
    #    classes leave broken rows behind. Turn enforcement on.
    # 2. Python's sqlite3 driver mishandles SAVEPOINTs by default. The recipe
    #    below (from the SQLAlchemy docs) fixes that, so the Excel import can
    #    roll back one bad row without losing the rest of the file.
    @event.listens_for(engine, "connect")
    def _sqlite_connect(dbapi_connection, _record):
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _sqlite_begin(conn):
        conn.exec_driver_sql("BEGIN")


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

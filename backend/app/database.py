import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text, event

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not configured")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )

local = DATABASE_URL.startswith("sqlite:")
if local:
    from sqlalchemy.dialects.sqlite import insert
else:
    from sqlalchemy.dialects.postgresql import insert

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"timeout": 15} if local else {"connect_timeout": 10}
)

if local:
    @event.listens_for(engine, "connect")
    def register_lower(connection, _):
        # SQLite lower() по умолчанию работает только с ASCII.
        connection.create_function("lower", 1, lambda s: s.lower() if s else s, deterministic=True)



def check_connection():
    with engine.connect() as connection:
        return connection.execute(text("SELECT 1")).scalar() == 1
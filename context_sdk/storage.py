from sqlalchemy import JSON, Column, Integer, MetaData, String, Table, create_engine

metadata = MetaData()
products = Table(
    "products",
    metadata,
    Column("tenant", String, primary_key=True),
    Column("id", String, primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("body", JSON, nullable=False),
)
events = Table(
    "events",
    metadata,
    Column("seq", Integer, primary_key=True),
    Column("tenant", String, index=True),
    Column("body", JSON, nullable=False),
)
decisions = Table(
    "decisions",
    metadata,
    Column("id", String, primary_key=True),
    Column("tenant", String, index=True),
    Column("body", JSON, nullable=False),
)


def database(path, immutable):
    engine = create_engine("sqlite://", creator=lambda: connect(path))
    metadata.create_all(engine)
    if immutable:
        with engine.begin() as conn:
            for operation in ("UPDATE", "DELETE"):
                conn.exec_driver_sql(f"""CREATE TRIGGER IF NOT EXISTS prevent_{operation}
                    BEFORE {operation} ON products BEGIN
                    SELECT RAISE(ABORT, 'immutable product'); END""")
    return engine


def connect(path):
    import sqlite3

    return sqlite3.connect(path, timeout=10, check_same_thread=False)

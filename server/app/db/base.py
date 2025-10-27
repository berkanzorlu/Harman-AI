from app.db.session import engine
from app import models  # noqa: F401


def init_db() -> None:
    from sqlalchemy import inspect

    inspector = inspect(engine)
    if not inspector.get_table_names():
        from app.models.base import Base

        Base.metadata.create_all(bind=engine)

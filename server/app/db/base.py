from app.db.session import engine
from app import models  # noqa: F401
from app.models.base import Base


def init_db() -> None:
    from sqlalchemy import inspect

    inspector = inspect(engine)
    if not inspector.get_table_names():
        Base.metadata.create_all(bind=engine)

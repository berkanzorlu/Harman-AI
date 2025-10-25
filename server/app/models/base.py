from datetime import datetime

from sqlalchemy.orm import DeclarativeBase, declared_attr


class Base(DeclarativeBase):
    id: int

    @declared_attr.directive
    def __tablename__(cls) -> str:  # type: ignore[misc]
        return cls.__name__.lower()

    created_at = None
    updated_at = None

    def touch(self) -> None:
        now = datetime.utcnow()
        if hasattr(self, "updated_at"):
            setattr(self, "updated_at", now)
        if hasattr(self, "created_at") and getattr(self, "created_at") is None:
            setattr(self, "created_at", now)

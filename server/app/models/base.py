from datetime import datetime

from sqlalchemy.orm import DeclarativeBase, declared_attr


class Base(DeclarativeBase):
    """Base declarative class with a helper for timestamp updates."""

    id: int

    @declared_attr.directive
    def __tablename__(cls) -> str:  # type: ignore[misc]
        return cls.__name__.lower()

    def touch(self) -> None:
        """Update timestamp fields if they are present on the model."""

        now = datetime.utcnow()
        if hasattr(self, "updated_at"):
            setattr(self, "updated_at", now)
        if getattr(self, "created_at", None) is None:
            setattr(self, "created_at", now)

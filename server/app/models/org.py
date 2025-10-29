from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin


class Org(Base, IDMixin):
    __tablename__ = "orgs"

    name: Mapped[str] = mapped_column(String(200), unique=True)
    memory_items = relationship("MemoryItem", back_populates="org")

from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class User(Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]

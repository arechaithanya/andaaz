from datetime import datetime, timezone
from sqlalchemy import String, Integer, JSON, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def now():
    return datetime.now(timezone.utc).isoformat()

class Recording(Base):
    __tablename__ = "recordings"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    filename: Mapped[str] = mapped_column(String)
    storage_key: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String)
    dish: Mapped[str] = mapped_column(String, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String, default="uploaded")
    stage: Mapped[int] = mapped_column(Integer, default=1)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    mode: Mapped[str] = mapped_column(String, default="demo")
    recipe_id: Mapped[str | None] = mapped_column(String, nullable=True)
    transcript: Mapped[dict] = mapped_column(JSON, default=dict)
    frames: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column(String, default=now)

class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    recording_id: Mapped[str] = mapped_column(String, unique=True)
    content: Mapped[dict] = mapped_column(JSON)
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String, default=now)

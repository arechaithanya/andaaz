from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import DATA

DATA.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DATA / 'cookbook.db'}", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def initialize():
    from . import models
    Base.metadata.create_all(engine)
    with Session.begin() as db:
        for record in db.query(models.Recording).filter(models.Recording.state == "processing"):
            record.state = "error"
            record.error = "Processing was interrupted. Please retry."

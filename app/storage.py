import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import (
    JSON,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import Session, declarative_base

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "data" / "workspace.db"
URL = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT}"
if URL.startswith("postgresql://"):
    URL = URL.replace("postgresql://", "postgresql+psycopg://", 1)
if URL.startswith("sqlite"):
    DEFAULT.parent.mkdir(exist_ok=True)
engine = create_engine(
    URL,
    connect_args={"check_same_thread": False, "timeout": 20}
    if URL.startswith("sqlite")
    else {},
    pool_pre_ping=True,
)
if URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def setup(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(254), unique=True, nullable=False)
    name = Column(String(80), nullable=False)
    password = Column(Text, nullable=False)


class Login(Base):
    __tablename__ = "sessions"
    token = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    expires = Column(Integer, nullable=False)


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    owner = Column(ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    created = Column(String(40), nullable=False)


class Scan(Base):
    __tablename__ = "scans"
    id = Column(Integer, primary_key=True)
    __table_args__ = (UniqueConstraint("parent", "from_finding"),)
    from_finding = Column(Integer)
    project = Column(ForeignKey("projects.id"), index=True, nullable=False)
    parent = Column(ForeignKey("scans.id"))
    created = Column(String(40), nullable=False)
    label = Column(String(100), nullable=False)
    files = Column(JSON, nullable=False)
    result = Column(JSON, nullable=False)
    summary = Column(JSON, nullable=False)


class Decision(Base):
    __tablename__ = "decisions"
    scan = Column(ForeignKey("scans.id"), primary_key=True)
    finding = Column(Integer, primary_key=True)
    status = Column(String(12), nullable=False)


@contextmanager
def session():
    with Session(engine, expire_on_commit=False) as db:
        with db.begin():
            yield db

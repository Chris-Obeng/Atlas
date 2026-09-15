from typing import Annotated

from fastapi import Depends
from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings

database_url = settings.sqlalchemy_url

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
)


def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("thread")}
    if "user_id" not in columns:
        raise RuntimeError(
            "Database migration required: thread.user_id column is missing. "
            "SQLModel cannot assign ownership for legacy threads safely. "
            "Recreate an empty database with SQLModel, or migrate each legacy "
            "thread only after choosing its explicit owner or deletion policy."
        )


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]

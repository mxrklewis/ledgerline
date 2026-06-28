"""
Ledgerline: Postgres Connection 
"""

from sqlalchemy import create_engine

from sqlalchemy.ext.asyncio import (
    create_async_engine, 
    async_sessionmaker
)


from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings



# To be used by App (Follows RLS) | uses pyscopg-3 async 

engine = create_async_engine(
    settings.DATABASE_URL, 
    pool_size=10, 
    max_overflow=5, 
    pool_pre_ping=True
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine, 
    autoflush=False, 
    autocommit=False,
    expire_on_commit=False  # prevents MissingGreenlet errors
)



# To be used by Background Workers & Service Roles (Bypasses RLS)  | Remains sync

superuser_engine = create_engine(
    settings.SUPERUSER_DATABASE_URL, 
    pool_size=10, 
    max_overflow=5, 
    pool_pre_ping=True
)

SuperUserSessionLocal = sessionmaker(
    bind=superuser_engine, 
    autoflush=False, 
    autocommit=False
)



Base = declarative_base()


async def init_db():
    # DO NOT USE Base.metadata.create_all() | Tables created by migrations
    return
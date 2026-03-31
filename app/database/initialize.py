"""
Ledgerline: Postgres Connection 
"""

import os

from sqlalchemy import create_engine

from sqlalchemy.ext.asyncio import (
    create_async_engine, 
    AsyncSession,
    async_sessionmaker
)


from sqlalchemy.orm import declarative_base, Session, sessionmaker

from contextlib import contextmanager



# To be used by App (Follows RLS) | uses pyscopg-3 async 

DATABASE_URL = os.environ.get(
    'DATABASE_URL', 'postgresql+psycopg://ledgerline:ledgerline@postgres:5432/ledgerline'
)

engine = create_async_engine(
    DATABASE_URL, 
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
SUPERUSER_DATABASE_URL = os.environ.get(
    'SUPERUSER_DATABASE_URL', 'postgresql+psycopg://ledgerline:ledgerline@postgres:5432/ledgerline'
)

superuser_engine = create_engine(
    SUPERUSER_DATABASE_URL, 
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
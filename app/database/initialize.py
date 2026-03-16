"""
Ledgerline: Postgres Connection 
"""

import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker


DATABASE_URL = os.environ.get(
    'DATABASE_URL', 'postgresql+psycopg://ledgerline:ledgerline@postgres:5432/ledgerline'
)


engine = create_engine(
    DATABASE_URL, 
    pool_size=10, 
    max_overflow=5, 
    pool_pre_ping=True
)


SessionLocal = sessionmaker(
    bind=engine, 
    autoflush=False, 
    autocommit=False
)


Base = declarative_base()




def init_db():
    # DO NOT USE Base.metadata.create_all() | Tables created by migrations
    return



def get_db():
    session = SessionLocal()

    try:
        yield session

    finally:
        session.close()
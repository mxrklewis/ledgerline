"""
Ledgerline: Postgres Connection 
"""

import os

from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from contextlib import contextmanager



# To be used by App (Follows RLS)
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



# To be used by Background Workers & Service Roles (Bypasses RLS)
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


def init_db():
    # DO NOT USE Base.metadata.create_all() | Tables created by migrations
    return



def get_db():
    session = SessionLocal()

    try:
        yield session

    except Exception as e:
        session.rollback()
        raise

    finally:
        session.close()





# the listener reads the session it was given
@event.listens_for(Session, 'after_begin')

def set_platform_id(
    session,
    transaction,
    conn
):
    
    platform_id = session.info.get('platform_id')

    conn.execute(
        text("SELECT set_config('app.platform_id', :platform_id, true)"),
        
        {'platform_id': str(platform_id) if platform_id else ''}
    )
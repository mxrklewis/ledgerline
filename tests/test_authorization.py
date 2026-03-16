"""
Authorization tests for RLS policies on Postgres.

"""

import os
import uuid
import pytest

from sqlalchemy import create_engine, text
from dotenv import load_dotenv


load_dotenv()

TEST_DATABASE_URL = os.environ.get('DATABASE_URL')
ROLE_NAME = 'app_user'


engine = create_engine(TEST_DATABASE_URL)

PLATFORM_A = str(uuid.uuid4())
PLATFORM_B = str(uuid.uuid4())

 
# ---- fixtures --------------------------------------------------------------

@pytest.fixture

def db_conn():
    """
    One connection per test, wrapped in a transaction 
    Ensures tests don't leak each other's data
    """
    conn = engine.connect()
    trans = conn.begin()

    conn.execute(text("INSERT INTO platforms (id, name) VALUES (:pid, :pname)"), 
                {"pid": PLATFORM_A, "pname": 'Platform A'})
    conn.execute(text("INSERT INTO platforms (id, name) VALUES (:pid, :pname)"), 
                 {"pid": PLATFORM_B, "pname": 'Platform B'})

    yield conn
    trans.rollback()
    conn.close()


def as_platform(conn, platform_id: str):
    """
    Set the session variable RLS policies key
    """
    conn.execute(text("SELECT set_config('app.platform_id', :platform_id, true)"), {'platform_id': platform_id})


def seed_account(
        conn, 
        platform_id: str,
        owner_name: str = 'test name', 
        balance: float = 0.0
) -> str:
    
    account_id = str(uuid.uuid4())

    conn.execute(
        text("""
            INSERT INTO accounts (id, platform_id, owner_name, balance) 
            VALUES (:id, :platform_id, :owner_name, :balance)
        """),

        {'id': account_id, 
         'platform_id': platform_id, 
         'owner_name': owner_name, 
         'balance': balance}
    )

    return account_id




# ---- core RLS enforcement ---------------------------------------------------

def test_platform_sees_only_their_own_accounts(db_conn):
    as_platform(db_conn, PLATFORM_A)
    seed_account(db_conn, platform_id=PLATFORM_A)

    as_platform(db_conn, PLATFORM_B)
    seed_account(db_conn, platform_id=PLATFORM_B)

    as_platform(db_conn, PLATFORM_A)
    rows = db_conn.execute(text("SELECT platform_id FROM accounts")).fetchall()

    assert all(row.platform_id == PLATFORM_A for row in rows)




def test_platform_cannot_select_another_platforms_account_by_id(db_conn):
    as_platform(db_conn, PLATFORM_B)
    other_platforms_account_id = seed_account(db_conn, platform_id=PLATFORM_B)

    as_platform(db_conn, PLATFORM_A)
    result = db_conn.execute(
        text('SELECT * FROM accounts WHERE id = :id'), 
        {'id': other_platforms_account_id}
    ).fetchall()

    # not a 403 -> the row is invisible
    assert result == []




def test_platform_cannot_update_another_platforms_account(db_conn):
    as_platform(db_conn, PLATFORM_B)
    other_platforms_account_id = seed_account(db_conn, platform_id=PLATFORM_B)

    as_platform(db_conn, PLATFORM_A)
    db_conn.execute(
        text("UPDATE accounts SET owner_name = 'jane' WHERE id = :id"),
        {'id': other_platforms_account_id},
    )

    # confirm the row is actually unchanged, not just that the update didn't error
    as_platform(db_conn, PLATFORM_B)
    row = db_conn.execute(
        text('SELECT owner_name FROM accounts WHERE id = :id'), 
        {'id': other_platforms_account_id}
    ).fetchone()

    assert row.owner_name != 'jane'




def test_platform_cannot_delete_another_platforms_account(db_conn):
    as_platform(db_conn, PLATFORM_B)
    other_platforms_account_id = seed_account(db_conn, platform_id=PLATFORM_B)

    as_platform(db_conn, PLATFORM_A)
    db_conn.execute(
        text("DELETE FROM accounts WHERE id = :id"), 
        {"id": other_platforms_account_id}
    )

    as_platform(db_conn, PLATFORM_B)
    row = db_conn.execute(
        text("SELECT * FROM accounts WHERE id = :id"), 
        {"id": other_platforms_account_id}
    ).fetchone()
    
    assert row is not None




def test_platform_cannot_insert_a_account_owned_by_someone_else(db_conn):
    as_platform(db_conn, PLATFORM_A)

    with pytest.raises(Exception):  # exact exception type depends on your policy/driver
        db_conn.execute(
            text("""
            INSERT INTO accounts (id, platform_id, owner_name) 
            VALUES (:id, :platform_id, 'x')
        """),
        {'id': str(uuid.uuid4()), 'platform_id': PLATFORM_B})





# ---- is RLS even switched on? ---------------------------------

def test_rls_is_enabled_and_forced_on_accounts_table(db_conn):
    """
    Guards against:
    A migration adds a new policy but forgets ENABLE/FORCE ROW LEVEL SECURITY, 
    or a later migration accidentally drops it. 
    """

    row = db_conn.execute(
        text("""
            SELECT relrowsecurity, relforcerowsecurity
            FROM pg_class
            WHERE relname = 'accounts'
        """)
    ).fetchone()

    assert row.relrowsecurity is True, 'RLS is not enabled on accounts'
    assert row.relforcerowsecurity is True, 'RLS is not forced — owner/superplatform would bypass it'




def test_rls_actually_applies_to_the_apps_db_role(db_conn):
    """
    RLS silently does nothing if the app connects as the table owner or a
    superplatform; both bypass RLS by default regardless of FORCE.
    """
    row = db_conn.execute(
        text("""
            SELECT rolsuper, rolbypassrls
            FROM pg_roles
            WHERE rolname = :rolname
        """),

        {'rolname': ROLE_NAME}
    ).fetchone()

    assert row.rolsuper is False, 'App DB role is a superplatform — RLS will be bypassed entirely'
    assert row.rolbypassrls is False, 'App DB role has BYPASSRLS — RLS will be bypassed entirely'






# ---- no session var leakage between requests --------------------------------

def test_session_variable_does_not_leak_across_transactions(db_conn):
    """
    platform context could leak across pooled connections
    """

    as_platform(db_conn, PLATFORM_A)
    db_conn.execute(text('COMMIT'))  # ends the transaction SET CONFIG was scoped to

    current = db_conn.execute(text("SELECT current_setting('app.platform_id', true)")).scalar()
    assert current != PLATFORM_A
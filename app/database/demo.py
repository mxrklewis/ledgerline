
from decimal import Decimal


from app.database.initialize import SessionLocal
from app.database.models import Account


def seed_demo_accounts():
    """
    Create two demo accounts on first boot so there's something to
    transact between immediately.
    """

    session = SessionLocal()

    try:
        if session.query(Account).count() > 0:
            return

        session.add_all([
            Account(id='acct_alice', owner_name='Alice', balance=Decimal('10000.00')),
            Account(id='acct_bob', owner_name='Bob', balance=Decimal('10000.00')),
        ])
        
        session.commit()

    finally:
        session.close()
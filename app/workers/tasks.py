"""
The two consumers.

- authorize_transaction
- settle_transaction

"""

import os
import time

from datetime import datetime, timezone
from app.workers.celeryApp import celeryApp

from app.database.initialize import SuperUserSessionLocal
from app.database.models import (
    Transaction, 
    Account, 
    LedgerEntry
)

from app.cache import set_balance_cache


SETTLEMENT_PROCESSING_SECONDS = float(os.environ.get('SETTLEMENT_PROCESSING_SECONDS', 2))



@celeryApp.task(
    name='app.workers.tasks.authorize_transaction', 
    acks_late=False
)

def authorize_transaction(
    transaction_id: str,
    platform_id: str
):

    session = SuperUserSessionLocal()

    try:
        txn = session.get(Transaction, transaction_id)
        if txn is None:
            return

        txn.status = 'authorizing'
        session.commit()


        payer = session.get(Account, txn.from_account_id)

        if payer is None or payer.balance < txn.amount:
            txn.status = 'declined'  # changed from 'failed'
            txn.declined_at = datetime.now(timezone.utc)
            session.commit()

            return


        txn.status = 'authorized'
        txn.authorized_at = datetime.now(timezone.utc)
        session.commit()

        settle_transaction.delay(transaction_id, platform_id)

    finally:
        session.close()




@celeryApp.task(
    name='app.workers.tasks.settle_transaction', 
    acks_late=True
)

def settle_transaction(
    transaction_id: str,
    platform_id: str
):

    session = SuperUserSessionLocal()

    try:
        txn = session.get(Transaction, transaction_id)
        if txn is None:
            return

        txn.status = 'settling'
        session.commit()

        time.sleep(SETTLEMENT_PROCESSING_SECONDS)  # simulated multi-step settlement work

        payer = session.get(Account, txn.from_account_id)
        payee = session.get(Account, txn.to_account_id)

        session.add(LedgerEntry(transaction_id=txn.id, platform_id=platform_id, account_id=payer.id, entry_type='debit', amount=txn.amount))
        session.add(LedgerEntry(transaction_id=txn.id, platform_id=platform_id, account_id=payee.id, entry_type='credit', amount=txn.amount))

        payer.balance = payer.balance - txn.amount
        payee.balance = payee.balance + txn.amount

        txn.status = 'settled'
        txn.settled_at = datetime.now(timezone.utc)
        session.commit()

        set_balance_cache(platform_id, payer.id, payer.balance)
        set_balance_cache(platform_id, payee.id, payee.balance)

    finally:
        session.close()
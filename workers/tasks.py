import os
import time
import logging
from decimal import Decimal

from workers.celery_app import celery_app
from app.db import SessionLocal, Transaction, Account, LedgerEntry
from app.cache import set_balance_cache

logger = logging.getLogger(__name__)

SETTLEMENT_PROCESSING_SECONDS = float(os.environ.get("SETTLEMENT_PROCESSING_SECONDS", 2))


@celery_app.task(name="workers.tasks.authorize_transaction", acks_late=False)
def authorize_transaction(transaction_id: str):
    session = SessionLocal()
    try:
        txn = session.get(Transaction, transaction_id)
        if txn is None:
            return

        txn.status = "authorizing"
        session.commit()

        payer = session.get(Account, txn.from_account_id)
        if payer is None or payer.balance < txn.amount:
            txn.status = "failed"
            session.commit()
            return

        txn.status = "authorized"
        session.commit()

        settle_transaction.delay(transaction_id)
    finally:
        session.close()


@celery_app.task(name="workers.tasks.settle_transaction", acks_late=True)
def settle_transaction(transaction_id: str):
    session = SessionLocal()
    try:
        txn = session.get(Transaction, transaction_id)
        if txn is None:
            return

        txn.status = "settling"
        session.commit()

        time.sleep(SETTLEMENT_PROCESSING_SECONDS)  # simulated multi-step settlement work

        payer = session.get(Account, txn.from_account_id)
        payee = session.get(Account, txn.to_account_id)

        session.add(LedgerEntry(transaction_id=txn.id, account_id=payer.id, entry_type="debit", amount=txn.amount))
        session.add(LedgerEntry(transaction_id=txn.id, account_id=payee.id, entry_type="credit", amount=txn.amount))

        payer.balance = payer.balance - txn.amount
        payee.balance = payee.balance + txn.amount

        txn.status = "settled"
        session.commit()

        set_balance_cache(payer.id, payer.balance)
        set_balance_cache(payee.id, payee.balance)
    finally:
        session.close()
"""
The two consumers.

- authorize_transaction
- settle_transaction

"""

import os
import time
import structlog

from datetime import datetime, timezone
from app.workers.celeryApp import celeryApp

from app.database.initialize import SuperUserSessionLocal
from app.database.models import (
    Transaction, 
    Account, 
    LedgerEntry
)

from app.cache import set_balance_cache


log = structlog.get_logger()

SETTLEMENT_PROCESSING_SECONDS = float(os.environ.get('SETTLEMENT_PROCESSING_SECONDS', 2))



@celeryApp.task(
    name='app.workers.tasks.authorize_transaction', 
    acks_late=True
)

def authorize_transaction(
    transaction_id: str,
    platform_id: str
):

    with SuperUserSessionLocal() as session: 
        txn = session.get(Transaction, transaction_id)
        
        if txn is None:
            log.error('authorization.transaction_not_found')
            return

        txn.status = 'authorizing'
        session.commit()

        payer = session.get(Account, txn.from_account_id)
        payee = session.get(Account, txn.to_account_id)

        # check available balance
        if payer is None or payer.available_balance < txn.amount:
            log.info('authorization.status', 
                    transaction_id=txn.id, 
                    platform_id=platform_id,
                    status='declined')

            txn.status = 'declined'  # changed from 'failed'
            txn.declined_at = datetime.now(timezone.utc)
            session.commit()

            return

        # hold the funds
        pending_transaction = txn.amount
        payer.pending_out = pending_transaction
        log.info('authorization.status', 
                transaction_id=txn.id, 
                platform_id=platform_id,
                status='authorizing')

        # update the payee's pending too
        payee.pending_in = pending_transaction


        # available balance
        # generated automatically in postgres [settled_balance - pending_out]

        txn.status = 'authorized'
        txn.authorized_at = datetime.now(timezone.utc)
        session.commit()

        log.info('authorization.status', 
                transaction_id=txn.id, 
                platform_id=platform_id,
                status='authorized')


        try:
            settle_transaction.delay(transaction_id, platform_id)
            log.info('transaction.enqueue.settlement', 
                     status='success',
                     transaction_id=txn.id)
        
        except Exception as e:
            # a row is authorized but no settlement task will ever process it
            log.info('transaction.enqueue.settlement', 
                    status='failed',
                    transaction_id=txn.id)
        




@celeryApp.task(
    name='app.workers.tasks.settle_transaction', 
    acks_late=True
)

def settle_transaction(
    transaction_id: str,
    platform_id: str
):

    with SuperUserSessionLocal() as session: 
        
        txn = session.get(Transaction, transaction_id)
        if txn is None:
            log.error('settlement.transaction_not_found')
            return

        txn.status = 'settling'
        session.commit()


        log.info('settlement.status', status='settling', transaction_id=txn.id)

        time.sleep(SETTLEMENT_PROCESSING_SECONDS)  # simulated multi-step settlement work

        log.info('settlement.status', status='cleared', transaction_id=txn.id)


        payer = session.get(Account, txn.from_account_id)
        payee = session.get(Account, txn.to_account_id)

        session.add(LedgerEntry(transaction_id=txn.id, platform_id=platform_id, account_id=payer.id, entry_type='debit', amount=txn.amount))
        session.add(LedgerEntry(transaction_id=txn.id, platform_id=platform_id, account_id=payee.id, entry_type='credit', amount=txn.amount))

        # the actual balance (settled_balance) now changes
        payer.settled_balance = payer.settled_balance - txn.amount
        payee.settled_balance = payee.settled_balance + txn.amount

        # we then clear the transaction's amount from the pending holds
        payer.pending_out = payer.pending_out - txn.amount
        payee.pending_in = payee.pending_in - txn.amount


        txn.status = 'settled'
        txn.settled_at = datetime.now(timezone.utc)
        session.commit()

        log.info('settlement.status', 
                transaction_id=txn.id, 
                status='settled')


        # CACHE: update the cached balances (good invalidation)
        set_balance_cache(platform_id, payer.id, payer.available_balance)
        set_balance_cache(platform_id, payee.id, payee.available_balance)
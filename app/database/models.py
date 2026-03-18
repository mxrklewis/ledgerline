"""
Ledgerline: Postgres Models 

    accounts        | current balance per account (mutated on settlement)
    transactions    | one row per payment request, tracks lifecycle status
    ledger_entries  | APPEND-ONLY double-entry rows (one debit + one credit per
                        settled transaction).
                        
Money is stored as Numeric/Decimal throughout, never float (avoids rounding errors)
"""

import uuid

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Column, 
    String, DateTime, Numeric, ForeignKey, Index, UUID
)

from sqlalchemy import ForeignKeyConstraint

from sqlalchemy.orm import relationship
from app.database.initialize import Base



# runs in python | use 'default' instead of 'server_default'
def utcnow():
    return datetime.now(timezone.utc)




class Platform(Base):
    __tablename__ = 'platforms'

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    # one platform can have multiple accounts
    # the 'cascade' section: deleting a platform deletes all associated accounts
    accounts = relationship('Account', back_populates='platform', cascade='all, delete-orphan')




class Account(Base):
    __tablename__ = 'accounts'

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    platform_id = Column(String, ForeignKey("platforms.id"), nullable=True)  # allows for existing data
    owner_name = Column(String, nullable=False)
    
    balance = Column(Numeric(18, 2), nullable=False, default=Decimal('0.00'))
    created_at = Column(DateTime(timezone=True), default=utcnow)


    # one account can only belong in one platform
    # no 'cascade delete': deleting an account should not delete a platform
    platform = relationship('Platform', back_populates='accounts')





class Transaction(Base):
    __tablename__ = 'transactions'

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    idempotency_key = Column(String, nullable=False)

    platform_id = Column(String, ForeignKey("platforms.id"), nullable=True) 

    from_account_id = Column(String, ForeignKey('accounts.id'), nullable=False)
    to_account_id = Column(String, ForeignKey('accounts.id'), nullable=False)

    amount = Column(Numeric(18, 2), nullable=False)
    currency = Column(String, nullable=False, default='USD')


    # submitted -> authorizing -> authorized -> settling -> settled
    #                        OR              -> failed (insufficient funds)
    status = Column(String, nullable=False, default='submitted')

    created_at = Column(DateTime(timezone=True), default=utcnow)

    authorized_at = Column(DateTime(timezone=True))
    declined_at = Column(DateTime(timezone=True))
    settled_at = Column(DateTime(timezone=True))

    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


    # each transaction has 2 ledger entries
    ledger_entries = relationship('LedgerEntry', back_populates='transaction', cascade='all, delete-orphan')


    __table_args__ = (
        # enforce that the sender account belongs to this platform
        ForeignKeyConstraint(
            ['from_account_id', 'platform_id'],
            ['accounts.id', 'accounts.platform_id']
        ),
        # enforce that the receiver account ALSO belongs to this exact same platform
        ForeignKeyConstraint(
            ['to_account_id', 'platform_id'],
            ['accounts.id', 'accounts.platform_id']
        ),
    )


# remember: idx format (table name)_(column name)
Index('idx_transactions_idempotency_key', Transaction.idempotency_key)






class LedgerEntry(Base):

    __tablename__ = 'ledger_entries'

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    transaction_id = Column(String, ForeignKey('transactions.id'), nullable=False)

    platform_id = Column(String, ForeignKey("platforms.id"), nullable=True) 

    account_id = Column(String, ForeignKey('accounts.id'), nullable=False)
    entry_type = Column(String, nullable=False)  # 'debit' | 'credit'
    amount = Column(Numeric(18, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    # a ledger entry belongs to only one transaction
    transaction = relationship('Transaction', back_populates='ledger_entries')


Index('idx_ledger_entries_transaction_id', LedgerEntry.transaction_id)





class ApiKey(Base):

    __tablename__ = 'api_keys'

    id = Column(UUID(as_uuid=True), primary_key=True, default=lambda: str(uuid.uuid4()))
    platform_id = Column(String, ForeignKey("platforms.id"), nullable=False)

    key_prefix = Column(String, nullable=False)
    key_hash = Column(String, unique=True, nullable=False)  # every key should be unique

    created_at = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True))

    revoked_at = Column(DateTime(timezone=True))
    last_used_at = Column(DateTime(timezone=True))


Index('idx_api_keys_key_hash', ApiKey.key_hash)
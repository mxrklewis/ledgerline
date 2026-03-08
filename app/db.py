"""
Postgres connection + models for Ledgerline.

  accounts        current balance per account (mutated on settlement)
  transactions    one row per payment request, tracks lifecycle status
  ledger_entries  APPEND-ONLY double-entry rows (one debit + one credit per
                  settled transaction). 

Money is stored as Numeric/Decimal throughout, never float
"""

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    create_engine, Column, String, DateTime, Numeric, ForeignKey, Index
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://ledgerline:ledgerline@postgres:5432/ledgerline"
)

engine = create_engine(DATABASE_URL, pool_size=10, max_overflow=5, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class Account(Base):
    __tablename__ = "accounts"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_name = Column(String, nullable=False)
    balance = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    idempotency_key = Column(String, nullable=False, index=True)

    from_account_id = Column(String, ForeignKey("accounts.id"), nullable=False)
    to_account_id = Column(String, ForeignKey("accounts.id"), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)
    currency = Column(String, nullable=False, default="USD")

    # submitted -> authorizing -> authorized -> settling -> settled
    #                                        \-> failed (insufficient funds)
    status = Column(String, nullable=False, default="submitted")

    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    ledger_entries = relationship("LedgerEntry", back_populates="transaction", cascade="all, delete-orphan")


class LedgerEntry(Base):
    """Append-only. Never updated, never deleted."""

    __tablename__ = "ledger_entries"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    transaction_id = Column(String, ForeignKey("transactions.id"), nullable=False)
    account_id = Column(String, ForeignKey("accounts.id"), nullable=False)
    entry_type = Column(String, nullable=False)  # "debit" | "credit"
    amount = Column(Numeric(18, 2), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    transaction = relationship("Transaction", back_populates="ledger_entries")


Index("ix_ledger_entries_transaction_id", LedgerEntry.transaction_id)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
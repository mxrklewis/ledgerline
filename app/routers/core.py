"""
Ledgerline: API Core 

POST /platforms             -> create a platform

POST /transactions          -> create a payment, publish to the authorization queue
GET  /transactions/{id}     -> transaction status 
GET  /transactions          -> list (paginated)

POST /accounts              -> create an account
GET  /accounts              -> list accounts
GET  /accounts/{id}/balance -> cache-aside balance read
"""

from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel

from decimal import Decimal
from sqlalchemy import select, text
from typing import Annotated

from sqlalchemy.exc import IntegrityError
from psycopg.errors import CheckViolation, UniqueViolation

from app.database.initialize import SessionLocal
from app.database.models import (
    Account, 
    Transaction,
    Platform
)

from app.cache import get_balance_cached
from app.workers.tasks import authorize_transaction


from app.dependencies.auth import verify_api_key
from app.dependencies.ratelimiter import id_limiter, ip_limiter


router = APIRouter()



TEST_RATE_LIMIT = '500/minute'  # allows us to load test efficiently



class CreateTransactionRequest(BaseModel):
    idempotency_key: str

    from_account_id: str
    to_account_id: str
    
    amount: Decimal
    currency: Annotated[str, 'USD']


class CreateAccountRequest(BaseModel):
    owner_name: str
    email: str
    initial_balance: Decimal = Decimal("0.00")


class CreatePlatformRequest(BaseModel):
    name: str
    email: str




# @limiter comes after @router
# current rate limits are placeholders (not optimized for proper measured scale)

@router.post('/platforms', status_code=201)
@ip_limiter.limit(TEST_RATE_LIMIT)  # no concept of platform id here   

def create_platform(
    request: Request,
    req: CreatePlatformRequest
):
    
    session = SessionLocal()

    try:
        # check email then insert (DB LEVEL Constraint Won't work for our setup)
        existing = session.execute(
            select(Platform).where(Platform.email == req.email)
        ).scalar_one_or_none()


        if existing is not None:
            # Eventually include some sort of verification to ensure platform actually owns the email
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='A Platform registered with this email already exists'
            )   


        account = Platform(
            name=req.name,
            email=req.email 
        )

        session.add(account)
        session.commit()

        session.refresh(account)

        return {
            'id': account.id, 
            'name': account.name,
            'email': account.email
        }    

    finally:
        session.close()




@router.post('/transactions', status_code=201)
@id_limiter.limit(TEST_RATE_LIMIT)

def create_transaction(
    request: Request,
    req: CreateTransactionRequest,
    platform_id: str = Depends(verify_api_key)
):

    session = SessionLocal()

    session.info['platform_id'] = platform_id

    try:
        existing = session.execute(
            select(Transaction).where(Transaction.idempotency_key == req.idempotency_key)
        ).scalar_one_or_none()


        if existing is not None:
            return {'id': existing.id, 'status': existing.status, 'idempotency_key': existing.idempotency_key}


        # query both accounts, filtering by the active platform
        accounts = session.query(Account).filter(
            Account.id.in_([req.from_account_id, req.to_account_id]),
            Account.platform_id == platform_id
        ).all()


        # if both accounts don't belong to this platform, abort immediately
        if len(accounts) != 2:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Sender and Receiver must belong to this platform !'
            )


        txn = Transaction(
            idempotency_key=req.idempotency_key,
            platform_id=platform_id,    # basis for RLS
            from_account_id=req.from_account_id,
            to_account_id=req.to_account_id,
            amount=req.amount,
            currency=req.currency,
            status='submitted',
        )

        session.add(txn)
        session.commit()
        session.refresh(txn)

     
        authorize_transaction.delay(txn.id, platform_id)

        return {'id': txn.id, 'status': txn.status, 'idempotency_key': txn.idempotency_key}


    # platform_id = NOT NULL | Enforced by Alembic Migration (DB Layer)
    except IntegrityError as e:
        # catch the exact 'NOT NULL' Check Violation
        if isinstance(e.orig, CheckViolation):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Missing platform id: Each transaction must come from a verified platform'
            )
        
    finally:
        session.close()




@router.get('/transactions/{transaction_id}')
@id_limiter.limit(TEST_RATE_LIMIT)

def get_transaction(
    request: Request,
    transaction_id: str,
    platform_id: str = Depends(verify_api_key)
):
    
    session = SessionLocal()

    session.info['platform_id'] = platform_id

    try:
        txn = session.get(Transaction, transaction_id)

        if txn is None:
            raise HTTPException(
                status_code=404, 
                detail='transaction not found'
            )

        return {
            'id': txn.id,
            'status': txn.status,
            'from_account_id': txn.from_account_id,
            'to_account_id': txn.to_account_id,
            'amount': str(txn.amount),
            'currency': txn.currency,
            'idempotency_key': txn.idempotency_key,
            'created_at': txn.created_at.isoformat(),
        }
    
    finally:
        session.close()




@router.get('/transactions')
@id_limiter.limit(TEST_RATE_LIMIT)

def list_transactions(
    request: Request,
    limit: int = 50, 
    offset: int = 0,
    platform_id: str = Depends(verify_api_key)
):
    
    session = SessionLocal()

    session.info['platform_id'] = platform_id

    try:
        txns = session.execute(
            select(Transaction).order_by(Transaction.created_at.desc()).limit(limit).offset(offset)
        ).scalars().all()

        return [{
                'id': t.id,
                'status': t.status, 
                'amount': str(t.amount), 
                'created_at': t.created_at.isoformat()
            } 

            for t in txns]

    finally:
        session.close()





@router.post('/accounts', status_code=201)
@id_limiter.limit(TEST_RATE_LIMIT)

def create_account(
    request: Request,
    req: CreateAccountRequest,
    platform_id: str = Depends(verify_api_key)
):
    
    session = SessionLocal()

    session.info['platform_id'] = platform_id

    try:
         # check email then insert (DB LEVEL Constraint Won't work for our setup)
        existing = session.execute(
            select(Account).where(Account.email == req.email)
        ).scalar_one_or_none()


        if existing is not None:
            # We get this details from platform: it is not our job to ensure account email belongs to the right account
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='An account registered with this email already exists'
            )   
        
        account = Account(
            owner_name=req.owner_name, 
            email=req.email,
            platform_id=platform_id,    # basis for RLS
            balance=req.initial_balance
        )

        session.add(account)
        session.commit()

        return {
            'id': account.id, 
            'owner_name': account.owner_name,
            'email': account.email,
            'balance': str(account.balance)
        }


    except IntegrityError as e:
        if isinstance(e.orig, CheckViolation):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Missing platform id: Each account must be tied to a verified platform'
            )
            

    finally:
        session.close()





@router.get('/accounts')
@id_limiter.limit(TEST_RATE_LIMIT)  # must be below @router

def list_accounts(
    request: Request,
    platform_id: str = Depends(verify_api_key)
):   
  
    session = SessionLocal()

    session.info['platform_id'] = platform_id

    try:
        accounts = session.execute(select(Account)).scalars().all()
        return [{
                'id': a.id, 
                'owner_name': a.owner_name, 
                'balance': str(a.balance) 
            } 

            for a in accounts]

    finally:
        session.close()




@router.get('/accounts/{account_id}/balance')
@id_limiter.limit(TEST_RATE_LIMIT)

def get_balance(
    request: Request,
    account_id: str,
    platform_id: str = Depends(verify_api_key)
):

    def db_fallback():
        session = SessionLocal()

        session.info['platform_id'] = platform_id

        try:
            account = session.get(Account, account_id)
            if account is None:
                return None
            return {'account_id': account.id, 'balance': str(account.balance)}

        finally:
            session.close()


    result = get_balance_cached(platform_id, account_id, db_fallback)

    if result is None:
        raise HTTPException(status_code=404, detail='account not found')

    return result
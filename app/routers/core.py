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

import structlog

from fastapi import APIRouter, HTTPException, Depends, status, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from decimal import Decimal
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated

from sqlalchemy.exc import IntegrityError
from psycopg.errors import CheckViolation

from app.database.session import get_db, get_public_db
from app.database.models import (
    Account, 
    Transaction,
    Platform
)

from app.cache import get_balance_cached
from app.workers.tasks import authorize_transaction


from app.config import settings
from app.dependencies.auth import verify_api_key
from app.dependencies.ratelimiter import id_limiter, ip_limiter


log = structlog.get_logger()

router = APIRouter()



GLOBAL_RATE_LIMIT = settings.GLOBAL_RATE_LIMIT  # allows us to test efficiently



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


@router.post('/platforms', status_code=status.HTTP_201_CREATED)
@ip_limiter.limit(GLOBAL_RATE_LIMIT)  # no concept of platform id here   

async def create_platform(
    request: Request,
    req: CreatePlatformRequest,
    session: AsyncSession = Depends(get_public_db)  # does not require an api key
):

   # check email then insert | DB LEVEL Constraint won't work for our setup
    result = await session.execute(
        select(Platform).where(Platform.email == req.email)
    )

    existing = result.scalar_one_or_none()


    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='A Platform registered with this email already exists'
        )


    platform = Platform(
        name=req.name,
        email=req.email
    )

    session.add(platform)

    await session.commit()
    await session.refresh(platform)

    log.info('platform.created', status='success', platform_id=platform.id)

    return {
        'id': platform.id,
        'name': platform.name,
        'email': platform.email
    }




@router.post('/transactions', status_code=status.HTTP_201_CREATED)
@id_limiter.limit(GLOBAL_RATE_LIMIT)

async def create_transaction(
    request: Request,
    req: CreateTransactionRequest,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):

    # add id context to the session to enable RLS to work | exists in all endpoints needing RLS
    session.info['platform_id'] = platform_id

    try:
        result = await session.execute(
            select(Transaction).where(Transaction.idempotency_key == req.idempotency_key)
        )

        existing = result.scalar_one_or_none()


        if existing is not None:
            return {'id': existing.id, 'status': existing.status, 'idempotency_key': existing.idempotency_key}


        # query both accounts, filtering by the active platform
        # note: query() isn't supported in async | converted to select()
       
        accounts_result = await session.execute(
            select(Account).filter(
                Account.id.in_([req.from_account_id, req.to_account_id]),
                Account.platform_id == platform_id
            )
        )

        accounts = accounts_result.scalars().all()


        # if both accounts don't belong to this platform, abort immediately
        if len(accounts) != 2:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Sender and Receiver must belong to the same platform'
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
        await session.flush()   # soft commit
        await session.refresh(txn)  

        await session.commit()  
        log.info('transaction.created', 
                status='success', transaction_id=txn.id, platform_id=platform_id)

        try:
            await run_in_threadpool(authorize_transaction.delay, txn.id, platform_id) 
            log.info('transaction.enqueue.authorization', transaction_id=txn.id, status='success')
        
        except Exception as e:
            # a row is committed but no task will ever process it
            log.error('transaction.enqueue.authorization', transaction_id=txn.id, status='failed')
            raise 

        
        return {'id': txn.id, 'status': txn.status, 'idempotency_key': txn.idempotency_key}


    # platform_id = NOT NULL | Enforced by Alembic Migration (DB Layer)
    except IntegrityError as e:
        # catch the exact 'NOT NULL' Check Violation
        if isinstance(e.orig, CheckViolation):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Missing platform id: Each transaction must come from a verified platform'
            )
    raise




@router.get('/transactions/{transaction_id}')
@id_limiter.limit(GLOBAL_RATE_LIMIT)

async def get_transaction(
    request: Request,
    transaction_id: str,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):

    session.info['platform_id'] = platform_id


    txn = await session.get(Transaction, transaction_id)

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





@router.get('/transactions')
@id_limiter.limit(GLOBAL_RATE_LIMIT)

async def list_transactions(
    request: Request,
    limit: int = 50, 
    offset: int = 0,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):
    
    session.info['platform_id'] = platform_id


    result = await session.execute(
            select(Transaction).order_by(Transaction.created_at.desc()).limit(limit).offset(offset)
        )
    
    txns = result.scalars().all()

    return [{
            'id': t.id,
            'status': t.status, 
            'amount': str(t.amount), 
            'created_at': t.created_at.isoformat()
        } 

        for t in txns]


@router.post('/accounts', status_code=status.HTTP_201_CREATED)
@id_limiter.limit(GLOBAL_RATE_LIMIT)

async def create_account(
    request: Request,
    req: CreateAccountRequest,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):  

    try:
        # check email then insert (DB LEVEL Constraint Won't work for our setup)
        result = await session.execute(
            select(Account).where(Account.email == req.email)
        )

        existing = result.scalar_one_or_none()


        if existing is not None:
            # We get these details from the platform | it is not our job to ensure account email belongs to the right account
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='An account registered with this email already exists'
            )   

        
        account = Account(
            owner_name=req.owner_name, 
            email=req.email,
            platform_id=platform_id,    # basis for RLS
            settled_balance=req.initial_balance     # initial balance = actual (settled) balance
        )

        session.add(account)
        await session.commit()
        
        log.info('account.created', status='success', account_id=account.id, platform_id=platform_id)

        return {
            'id': account.id, 
            'owner_name': account.owner_name,
            'email': account.email,
            'balance': str(account.available_balance)
        }


    except IntegrityError as e:
        if isinstance(e.orig, CheckViolation):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Missing platform id: Each account must be tied to a verified platform'
            )
    raise





@router.get('/accounts')
@id_limiter.limit(GLOBAL_RATE_LIMIT)  # must be below @router

async def list_accounts(
    request: Request,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):   

    session.info['platform_id'] = platform_id

    result = await session.execute(select(Account))
    accounts = result.scalars().all()

    return [{
            'id': a.id, 
            'owner_name': a.owner_name, 
            'balance': str(a.available_balance) 
        } 

        for a in accounts]





@router.get('/accounts/{account_id}/balance')
@id_limiter.limit(GLOBAL_RATE_LIMIT)

async def get_balance(
    request: Request,
    account_id: str,
    platform_id: str = Depends(verify_api_key),
    session: AsyncSession = Depends(get_db)
):

    # must become async
    async def db_fallback():
        session.info['platform_id'] = platform_id
        
        account = await session.get(Account, account_id)
        
        if account is None:
            return None

        return {'account_id': account.id, 
                'balance': str(account.available_balance)}


    result = await get_balance_cached(platform_id, account_id, db_fallback)

    if result is None:
        raise HTTPException(status_code=404, detail='account not found')

    return result
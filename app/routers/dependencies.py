"""
Ledgerline: API Extras

Holds all endpoints that support the fucntioning of ledgerline
"""

import structlog

from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel

from datetime import datetime, timezone, timedelta

from app.database.session import get_db, get_public_db
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.exc import IntegrityError
from psycopg.errors import ForeignKeyViolation

from app.config import settings
from app.dependencies.auth import _create_api_key, verify_api_key
from app.dependencies.ratelimiter import ip_limiter



GLOBAL_RATE_LIMIT = settings.GLOBAL_RATE_LIMIT


log = structlog.get_logger()

router = APIRouter()



class ApiKeyRequest(BaseModel):
    platform_id: str

    


@router.post(
    '/api-keys',
    status_code = status.HTTP_201_CREATED
)
@ip_limiter.limit(GLOBAL_RATE_LIMIT)

async def request_api_key(
    request: Request,
    payload: ApiKeyRequest,  # users send a JSON Body (not params)
    session: AsyncSession = Depends(get_public_db) # does not require an api key 
):
    """
    Request an API Key
    """

    try:
        result = await session.execute(
            text("""
                    SELECT COUNT(*) 
                        FROM api_keys       
                    WHERE platform_id = :platform_id
                    AND revoked_at IS NULL 
                    AND expires_at IS NULL; -- the key is active and hasn't been rotated
            """),

            params = {
                'platform_id': payload.platform_id
            }
        )

        row = result.mappings().one()

        active_keys = row['count']

 
        if active_keys >= settings.MAX_KEYS_PER_TENANT:
            raise HTTPException(
                status_code = status.HTTP_409_CONFLICT,
                detail = f'An API Key is already registered to this ID. Rotate your existing key for a new one'
            )

        else:
            result = await _create_api_key(
                platform_id = payload.platform_id,
                session = session   # pass the same session
            )

            if result is not None:
                log.info('api_key.created', 
                        status='success',
                        api_key_id=result['key_id'], 
                        platform_id=payload.platform_id )

                
                # return raw key only | redact API Key UUID
                return {
                    'key': result['raw_key'],
                    'details': {
                        'message': 'API Key created successfully',
                        'warning': 'Please store this key securely as it will not be retrievable again.'
                    }
                }

            else:
                log.info('api_key.created', 
                        status='failed',
                        api_key_id=result['key_id'], 
                        platform_id=payload.platform_id )
                raise


    except IntegrityError as e:
        if isinstance(e.orig, ForeignKeyViolation):     # e.orig (original error)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='A valid platform ID is needed to create a key'
            )
        
        raise





@router.post(
    '/api-keys/rotate',
    status_code = status.HTTP_201_CREATED,
)
@ip_limiter.limit(GLOBAL_RATE_LIMIT)

async def rotate_api_keys(
    request: Request,
    platform_id: str = Depends(verify_api_key),  # only verified platforms can rotate keys
    session: AsyncSession = Depends(get_db)
):
    """
    Rotate API Keys
    """

    # softly revoke | schedule an expiry of the existing key(s)
    # existing keys are valid for some time before they become unusable

    scheduled_expiry = datetime.now(timezone.utc) + timedelta(hours=settings.GRACE_PERIOD)

    # await db query execution
    result = await session.execute(
        text("""
                UPDATE api_keys
                SET expires_at = :scheduled_expiry 
                    WHERE platform_id = :platform_id
                    AND revoked_at IS NULL 
                    AND expires_at IS NULL;   -- checks only non rotated keys

                RETURNING id;
        """),

        params = {
            'platform_id': platform_id,
            'scheduled_expiry': scheduled_expiry
        }
    )

    await session.commit()   # Update = write operation

    key_id = result.scalar_one_or_none


    # create new key
    create_key_result = await request_api_key(
        payload = ApiKeyRequest(
            platform_id = platform_id
        ),
        request=request,
        session=session
    )


    if create_key_result:
        create_key_result['rotation_status'] = 'success'

        log.info('api_key.rotate', 
                rotation_status='success',
                key_id=key_id, 
                platform_id=platform_id)

    else:
        log.error('api_key.rotate', 
                rotation_status='failed',
                key_id=key_id, 
                platform_id=platform_id)


    return create_key_result
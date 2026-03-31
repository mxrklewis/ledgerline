"""
Ledgerline: API Extras

Holds all endpoints that support the fucntioning of ledgerline
"""

from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel

from datetime import datetime, timezone, timedelta

from app.database.session import get_db, get_public_db
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.exc import IntegrityError
from psycopg.errors import ForeignKeyViolation

from app.dependencies.auth import _create_api_key, verify_api_key
from app.dependencies.ratelimiter import id_limiter, ip_limiter


router = APIRouter()



MAX_KEY_LIMIT = 1
GRACE_PERIOD = 24   # in hours
TEST_RATE_LIMIT = '500/minute'  # allows us to load test efficiently


class ApiKeyRequest(BaseModel):
    platform_id: str


    

@router.post(
    '/api-key',
    status_code = status.HTTP_201_CREATED
)
@ip_limiter.limit(TEST_RATE_LIMIT)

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

 
        if active_keys >= MAX_KEY_LIMIT:
            raise HTTPException(
                status_code = status.HTTP_409_CONFLICT,
                detail = f'An API Key is already registered to this ID. Rotate your existing key for a new one'
            )

        else:
            key = await _create_api_key(
                platform_id = payload.platform_id,
                session = session   # pass the same session
            )

            return key


    except IntegrityError as e:
        if isinstance(e.orig, ForeignKeyViolation):     # e.orig (original error)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='A valid platform ID is needed to create a key'
            )
        
        raise





@router.post(
    '/api-key/rotate',
    status_code = status.HTTP_201_CREATED,
)
@ip_limiter.limit(TEST_RATE_LIMIT)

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

    scheduled_expiry = datetime.now(timezone.utc) + timedelta(hours=GRACE_PERIOD)

    # await db query execution
    result = await session.execute(
        text("""
                UPDATE api_keys
                SET expires_at = :scheduled_expiry 
                    WHERE platform_id = :platform_id
                    AND revoked_at IS NULL 
                    AND expires_at IS NULL;   -- checks only non rotated keys
        """),

        params = {
            'platform_id': platform_id,
            'scheduled_expiry': scheduled_expiry
        }
    )

    await session.commit()   # Update = write operation

    result_mapping = result.mappings().one() if result.returns_rows else None


    # create new key
    return await request_api_key(
        payload = ApiKeyRequest(
            platform_id = platform_id
        ),
        request=request,
        session=session
    )
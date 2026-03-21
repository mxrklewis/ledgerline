"""
Ledgerline: API Extras

Holds all endpoints that support the fucntioning of ledgerline
"""

from fastapi import APIRouter, HTTPException, Depends, status, Request
from pydantic import BaseModel

from datetime import datetime, timezone, timedelta

from app.database.initialize import SessionLocal
from sqlalchemy import text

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

def request_api_key(
    payload: ApiKeyRequest,  # users send a JSON Body (not params)
    request: Request
):
    """
    Request an API Key
    """

    session = SessionLocal()

    try:
        result = session.execute(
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
        ).mappings().one()

    
        active_keys = result['count']
 
        if active_keys >= MAX_KEY_LIMIT:
            raise HTTPException(

                status_code = status.HTTP_409_CONFLICT,

                detail = f'An API Key is already registered to this ID. Rotate your existing key for a new one'
            )

        else:
            key = _create_api_key(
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

    finally:
        session.close()





@router.post(
    '/api-key/rotate',
    status_code = status.HTTP_201_CREATED,
)
@ip_limiter.limit(TEST_RATE_LIMIT)

def rotate_api_keys(
    request: Request,
    platform_id: str = Depends(verify_api_key),  # only verified platforms can rotate keys
):
    """
    Rotate API Keys
    """

    session = SessionLocal()
    
    try:
        # softly revoke | schedule an expiry of the existing key(s)
        # existing keys are valid for some time before they become unusable

        scheduled_expiry = datetime.now(timezone.utc) + timedelta(hours=GRACE_PERIOD)

        result = session.execute(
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

        session.commit()   # Update = write operation

        result_mapping = result.mappings().one() if result.returns_rows else None


        # create new key
        return request_api_key(
            ApiKeyRequest(
                platform_id = platform_id
            )
        )


    finally:
        session.close()
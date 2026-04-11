"""
Ledgerline: Auth and Secure Access
"""

import os
import secrets
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPBearer, 
    HTTPAuthorizationCredentials
)


from app.database.initialize import AsyncSessionLocal
from app.database.models import ApiKey




# automatically looks for 'Authorization' header and extracts the token 
security = HTTPBearer()


APP_NAME = os.getenv('APP_NAME', 'ledgerline')
PREFIX = f"{APP_NAME}_"




def _hash(raw_key: str):
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()   # cpu bound


async def _create_api_key(
    platform_id: str,
    session: AsyncSession
):

    try:          
        # generate a new random key | url_safe is better here than hex
        random_bytes = secrets.token_urlsafe(32)
        raw_key = f"{PREFIX}{random_bytes}"

     
        # compute SHA-256 hash for secure storage
        key_hash = _hash(raw_key)

        # store the key
        new_key = ApiKey(
            platform_id = platform_id,
            key_prefix = PREFIX,
            key_hash=key_hash
        )
        
        session.add(new_key)
        await session.commit()

 
        # return raw key ONCE and do NOT log it | for security | redact key_id in endpoint
        return {
            'key_id': new_key.id,
            'raw_key': raw_key,
        }

    finally:
        await session.close()





# uses: Bearer <token>

async def verify_api_key(
    creds: HTTPAuthorizationCredentials = Depends(security)
):  

    session = AsyncSessionLocal()

    try:
        # automatically grabbed from the request's header
        token = creds.credentials
        
        if not token.startswith(PREFIX):
            raise HTTPException(
                status_code = status.HTTP_401_UNAUTHORIZED, 
                detail = 'Invalid key format'
            )


        key_hash = _hash(token)

        result = await session.execute(
            select(ApiKey).where(ApiKey.key_hash == key_hash)
        )


        # we expect one record coming back
        result_mapping = result.mappings().one_or_none()

        api_key_record: ApiKey = result_mapping['ApiKey'] if result_mapping else None

        if not api_key_record:
            raise HTTPException(
                status_code = status.HTTP_401_UNAUTHORIZED, 
                detail = 'Invalid API key'
            )


        # verify revocation status of the key
        if api_key_record.revoked_at:
            raise HTTPException(
                status_code = status.HTTP_401_UNAUTHORIZED, 
                detail = 'Key revoked'
            )


        # check if key has an expiry date + if its expired (rotated key)
        if api_key_record.expires_at:
            if api_key_record.expires_at < datetime.now(timezone.utc):
                raise HTTPException(
                    status_code = status.HTTP_401_UNAUTHORIZED, 
                    detail = 'Key expired'
            )


        # return the client ID
        # we have successfully authenticated this user/platform
        return api_key_record.platform_id


    except Exception:
        await session.rollback()
        raise

    finally:
        await session.close()
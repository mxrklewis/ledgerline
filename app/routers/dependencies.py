"""
Ledgerline: API Extras

Holds all endpoints that support the fucntioning of ledgerline
"""

import os
import secrets
import hashlib

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.database.initialize import SessionLocal
from sqlalchemy import text

from app.database.models import ApiKey



router = APIRouter()



APP_NAME = os.getenv('APP_NAME', 'ledgerline')
MAX_KEY_LIMIT = 2



class ApiKeyRequest(BaseModel):
    client_id: str




def _hash(raw_key: str):
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()


def _create_api_key(
    client_id: str
):
    
    session = SessionLocal()

    try:
        prefix = f"{APP_NAME}_"
            
        # generate a new random key
        # url_safe is better here than hex
        random_bytes = secrets.token_urlsafe(32)
        raw_key = f"{prefix}{random_bytes}"
     
        # compute SHA-256 hash
        key_hash = _hash(raw_key)
    
        # store the key
        new_key = ApiKey(
            client_id = client_id,
            key_prefix = prefix,
            key_hash=key_hash
        )
        
        session.add(new_key)
        session.commit()
 
        # return raw key once
        # do NOT log it
        return {
            "raw_key": raw_key,
        }

    finally:
        session.close()


    

@router.post(
    '/api-key',
    status_code = status.HTTP_201_CREATED
)

def request_api_key(
    payload: ApiKeyRequest  # users send a JSON Body (not params)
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
                        
                    WHERE client_id = :client_id 
                    AND revoked_at IS NULL 
                    AND (expires_at IS NULL OR expires_at > NOW());
            """),

            params = {
                'client_id': payload.client_id
            }
        ).mappings().one()

    
        active_keys = result['count']
 
        if active_keys >= MAX_KEY_LIMIT:
            raise HTTPException(

                status_code = status.HTTP_409_CONFLICT,

                detail = f"""
                    Maximum of {MAX_KEY_LIMIT} active API Keys reached. Revoke an existing key first.
                """
            )

        else:
            return _create_api_key(
                client_id = payload.client_id
            )


    finally:
        session.close()
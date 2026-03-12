"""
Ledgerline: API Extras

Holds all endpoints that support the fucntioning of ledgerline
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.database.initialize import SessionLocal
from sqlalchemy import text


from app.dependencies.auth import _create_api_key


router = APIRouter()



MAX_KEY_LIMIT = 2


class ApiKeyRequest(BaseModel):
    client_id: str


    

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

                detail = f'Maximum of {MAX_KEY_LIMIT} active API Keys reached. Revoke an existing key first.'
            )

        else:
            return _create_api_key(
                client_id = payload.client_id,
                session = session   # pass the same session
            )


    finally:
        session.close()
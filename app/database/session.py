import os

from fastapi import Depends

from sqlalchemy import text

from app.database.initialize import AsyncSessionLocal
from app.dependencies.auth import verify_api_key



async def get_db(
    platform_id: str = Depends(verify_api_key),
):
    
    session = AsyncSessionLocal()   # just creating an instance | no await


    try:
        # we set platform ID as soon as we create a session
        await session.execute(
            text("SELECT set_config('app.platform_id', :platform_id, true)"),
            {'platform_id': str(platform_id) if platform_id else ''}
        )

        yield session


    except Exception as e:
        await session.rollback()
        raise

    finally:
        await session.close()



# used for non authenticated endpoints (/platforms and /api-keys)
async def get_public_db():
    
    session = AsyncSessionLocal()   # just creating an instance | no await

    try:
        yield session

    except Exception as e:
        await session.rollback()
        raise

    finally:
        await session.close()
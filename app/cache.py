"""
Redis Cache layer for account balance reads.

Amounts are cached as strings (not floats) to preserve Decimal precision
across the JSON round-trip [Good Practice]

"""

import os

import json
import redis.asyncio as redis

from decimal import Decimal


REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')
CACHE_TTL_SECONDS = 30


_client = redis.from_url(
    REDIS_URL, 
    decode_responses=True, 
    socket_timeout=2
)



# now includes platform_id for security and authorization

def _key(platform_id: str, account_id: str) -> str:     # remains sync (this is CPU bound)
    return f'account:balance:{platform_id}:{account_id}'


async def get_balance_cached(platform_id: str, account_id: str, db_fallback_fn):
    
    cached = await _client.get(_key(platform_id, account_id))   # await cache retrieval

    if cached is not None:
        return json.loads(cached)


    value = await db_fallback_fn()

    if value is not None:       # await cache setting
        _client.set(
            _key(platform_id, account_id), 
            json.dumps(value, default=str), 
            ex=CACHE_TTL_SECONDS
        )

    return value




async def set_balance_cache(platform_id: str, account_id: str, balance: Decimal):
    await _client.set(
        _key(platform_id, account_id), 
        json.dumps({'account_id': account_id, 'balance': str(balance)}), 
        ex=CACHE_TTL_SECONDS
    )




async def invalidate_balance_cache(platform_id: str, account_id: str):
    await _client.delete(_key(platform_id, account_id))



async def healthcheck() -> bool:
    try:
        return await _client.ping()

    except redis.RedisError:
        return False
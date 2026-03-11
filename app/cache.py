"""
Redis Cache layer for account balance reads.

Amounts are cached as strings (not floats) to preserve Decimal precision
across the JSON round-trip [Good Practice]
"""

import os

import json
import redis

from decimal import Decimal


REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')
CACHE_TTL_SECONDS = 30


_client = redis.Redis.from_url(
    REDIS_URL, 
    decode_responses=True, 
    socket_timeout=2
)



def _key(account_id: str) -> str:
    return f'account:balance:{account_id}'


def get_balance_cached(account_id: str, db_fallback_fn):
    
    cached = _client.get(_key(account_id))

    if cached is not None:
        return json.loads(cached)

    value = db_fallback_fn()


    if value is not None:
        _client.set(_key(account_id), json.dumps(value, default=str), ex=CACHE_TTL_SECONDS)

    return value




def set_balance_cache(account_id: str, balance: Decimal):
    _client.set(_key(account_id), json.dumps({'account_id': account_id, 'balance': str(balance)}), ex=CACHE_TTL_SECONDS)



def invalidate_balance_cache(account_id: str):
    _client.delete(_key(account_id))



def healthcheck() -> bool:
    try:
        return _client.ping()

    except redis.RedisError:
        return False

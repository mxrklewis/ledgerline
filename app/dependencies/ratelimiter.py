"""
Ledgerline: Rate Limiting
"""

from fastapi import Request
from slowapi import Limiter

from fastapi.security import HTTPAuthorizationCredentials
from app.dependencies.auth import verify_api_key, _hash


def prepare_header_for_verification(header):
    scheme_ = header[:6] if header is not None else None
    token = header[7:] if header is not None else None

    return HTTPAuthorizationCredentials(
        scheme=scheme_,
        credentials=token
    )

    

# KEY FUNCTIONS

# rate limit on platform id
def get_id(request: Request):

    bearer_header = request.headers.get('Authorization')

    creds = prepare_header_for_verification(bearer_header)

    # we don't need the actual ID ! Just a unique identifier 
    # we can therefore skip the DB lookup and just hash the api key (which will act as the unique identifier)
    # this keeps our function sync

    return _hash(creds.credentials)



# rate limit on IP
def get_ip(request: Request):

    return request.client.host




# LIMITERS
id_limiter = Limiter(
    key_func=get_id
)

ip_limiter = Limiter(
    key_func=get_ip
)
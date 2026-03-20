"""
Ledgerline: Rate Limiting
"""

from fastapi import Request
from slowapi import Limiter

from fastapi.security import HTTPAuthorizationCredentials
from app.dependencies.auth import verify_api_key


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
    platform_id = verify_api_key(creds=creds)

    return platform_id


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
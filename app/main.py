"""
Ledgerline: API Entrypoint
"""

import os

from contextlib import asynccontextmanager

from fastapi import FastAPI

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.database.initialize import init_db

from app.routers import core, dependencies
from app.cache import healthcheck as redis_healthcheck

from app.dependencies.ratelimiter import id_limiter, ip_limiter


APP_NAME = os.environ.get('APP_NAME', 'My Api')
VERSION = os.environ.get('VERSION', '1.0.0')



@asynccontextmanager

async def lifespan(app: FastAPI):
    """
    Application lifespan: startup and shutdown events.
    """

    # no await | functions are sync
    init_db() 

    yield
    


app = FastAPI(
    title=APP_NAME,
    description='',
    version=VERSION,
    lifespan=lifespan,
    docs_url='/docs',
    redoc_url='/redoc'
)



# rate limiter
app.state.limiter = id_limiter  # use any limiter

app.add_exception_handler(
    exc_class_or_status_code=RateLimitExceeded,
    handler=_rate_limit_exceeded_handler
)



# include API routers
app.include_router(core.router, tags = ['main'])
app.include_router(dependencies.router, tags = ['dependencies'])




@app.get('/health')

def health():
    return {
        'api': 'ok', 
        'redis': redis_healthcheck()
    }



@app.get('/')

def root():
    """ Root endpoint. """
    
    return {
        'name': APP_NAME,
        'version': VERSION,
        'docs': '/docs',
        'health': '/health'
    }
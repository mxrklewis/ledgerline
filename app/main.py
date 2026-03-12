"""
Ledgerline: FastAPI app entry point
"""

import os

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database.initialize import init_db
from app.database.demo import seed_demo_accounts

from app.routers import main, dependencies
from app.cache import healthcheck as redis_healthcheck


APP_NAME = os.environ.get('APP_NAME', 'ledgerline')



@asynccontextmanager

async def lifespan(app: FastAPI):
    """
    Application lifespan: startup and shutdown events.
    """

    # no await | functions are sync
    init_db()
    seed_demo_accounts()

    yield
    



app = FastAPI(
    title='Ledgerline',
    description='',
    version='1.0.0',
    lifespan=lifespan,
    docs_url='/docs',
    redoc_url='/redoc'
)



# include API routers
app.include_router(main.router, tags = ['Main'])
app.include_router(dependencies.router, tags = ['Dependencies'])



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
        'version': '1.0.0',
        'docs': '/docs',
        'health': '/health'
    }
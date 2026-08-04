"""
Ledgerline: API Entrypoint
"""

import structlog

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.database.initialize import init_db

from app.routers import core, dependencies
from app.cache import healthcheck as redis_healthcheck

from opentelemetry import trace
from opentelemetry.trace import format_trace_id
from app.telemetry.setup import structlog_configuration

from app.dependencies.ratelimiter import (
    id_limiter, 
    get_id
)




@asynccontextmanager

async def lifespan(app: FastAPI):
    """
    Application lifespan: startup and shutdown events.
    """
    structlog_configuration()   # fast enough to not block ! 
    
    log = structlog.get_logger()
    log.info('API starting up')

    yield

    log.info('API shutting down')
    


app = FastAPI(
    title=settings.APP_NAME,
    description='',
    version=settings.VERSION,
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



# add a platform ID to every trace and a Trace ID to every response for easier auditing
@app.middleware("http")

async def platform_tracing_middleware(request: Request, call_next):

    current_span = trace.get_current_span()
    span_context = current_span.get_span_context()

    # some requests might not be authenticated
    try:
        platform_id = get_id(request=request)  

    except Exception as e:
        platform_id = None

    # tag the span with tenant info, if recording
    if current_span.is_recording():
        if platform_id is not None:
            current_span.set_attribute("platform_id", platform_id)


    response = await call_next(request)

    # attach the Trace ID to the response
    if span_context is not None and span_context.is_valid:
        response.headers["X-Trace-ID"] = format_trace_id(span_context.trace_id)

    return response



# include API routers
app.include_router(core.router, tags = ['main'])
app.include_router(dependencies.router, tags = ['dependencies'])




@app.get('/')

def root():
    """
    API root endpoint with service information.
    """
    return {
        'service': f'{settings.APP_NAME} API',
        'version': settings.VERSION,
        'status': 'operational',
        'start-here': '/docs',
        'health': '/health',
        'readiness-check': '/ready'
    }



@app.get('/health')

async def health():
    return {
        'api': 'ok', 
        'redis': redis_healthcheck()
    }



@app.get('/')

async def root():
    """ Root endpoint. """
    
    return {
        'name': settings.APP_NAME,
        'version': settings.VERSION,
        'docs': '/docs',
        'health': '/health'
    }
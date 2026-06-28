from pydantic import Field

from pydantic_settings import BaseSettings



class Settings(BaseSettings):
    
    # application
    APP_NAME: str = 'Ledgerline'
    VERSION: str = '1.0.0'

    API_PORT: int = 8000
    BASE_URL: str = f'http://localhost:${API_PORT}'
    
    LOG_LEVEL: str = 'INFO'
    LOG_FORMAT: str = 'json'  # json | console

    
    SETTLEMENT_PROCESSING_SECONDS: int = Field(default=30, description='simulated processing time in seconds')  


    # database
    DATABASE_URL: str = Field(..., min_length=1, description='postgres url used by the app')
    SUPERUSER_DATABASE_URL: str = Field(..., min_length=1, description='postgres url used by the workers and superusers')
    
    ALEMBIC_DATABASE_URL: str = Field(default=SUPERUSER_DATABASE_URL, min_length=1, description='postgres url used for migrations')


    # redis 
    REDIS_URL: str = Field(..., min_length=1)

    # rabbit mq
    RABBITMQ_URL: str = Field(..., min_length=1)


    # system
    MAX_KEYS_PER_TENANT: int = 1
    REVOKED_KEY_GRACE_PERIOD: int = Field(..., description='no of hours to extend the lifespan of a key after revocation') 

    GLOBAL_RATE_LIMIT: str = Field(default='500/min', description='one limit used for all endpoints')

    CACHE_TTL_SECONDS: int = 30





settings = Settings()
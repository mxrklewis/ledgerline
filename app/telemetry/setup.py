import sys
import os

import structlog
from opentelemetry import trace


LOG_FORMAT = os.environ.get('LOG_FORMAT', 'json')


# configure structured logging defaults
structlog.configure(

    processors=[
        structlog.contextvars.merge_contextvars,   # context binding (req id + metadata)

        structlog.processors.TimeStamper(fmt='iso'),
        structlog.processors.add_log_level,

        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,   # for tracebacks

        # rendering comes last (dont sort dict keys: maintain original order)
        structlog.processors.JSONRenderer(sort_keys=False) if LOG_FORMAT == 'json' 
        else structlog.dev.ConsoleRenderer(sort_keys=False),
    ],

    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,

    logger_factory=structlog.WriteLoggerFactory(file=sys.stdout),
    cache_logger_on_first_use=True,
)



log = structlog.get_logger()
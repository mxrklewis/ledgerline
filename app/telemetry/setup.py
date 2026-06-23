import sys
import os

import structlog
import logging
from opentelemetry import trace


LOG_FORMAT = os.environ.get('LOG_FORMAT', 'json')



def add_otel_trace(logger, log_method, event_dict):    
    """
    Scans for a background OpenTelemetry trace. 

    If found, it stamps the IDs (trace + span) onto an JSON log.
        - modifies the event dict
    """

    span = trace.get_current_span()

    # if an active trace exists
    if span.is_recording():

        # grab the hidden context
        context = span.get_span_context()
        
        # extract trace + span id and inject them into our log's JSON dict
        event_dict['trace_id'] = format(context.trace_id)
        event_dict['span_id'] = format(context.span_id)
        
        return event_dict





def structlog_configuration():
    # configure structured logging defaults 
    structlog.configure(

    processors=[
        structlog.contextvars.merge_contextvars,   # context binding (req id + metadata)

        structlog.processors.TimeStamper(fmt='iso'),
        structlog.processors.add_log_level,

        add_otel_trace,

        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,   # for tracebacks

        # rendering comes last (dont sort dict keys: maintain original order)
        structlog.processors.JSONRenderer(sort_keys=False) if LOG_FORMAT == 'json' 
        else structlog.dev.ConsoleRenderer(sort_keys=False),
    ],

    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,

    logger_factory=structlog.WriteLoggerFactory(file=sys.stdout),
    cache_logger_on_first_use=True,
)
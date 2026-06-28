"""
Celery configuration.

Two queues:
  - `authorization`: Fast, default (early) ack. 
                     Checks funds, moves a transaction to 'authorized'.

  - `settlement`   : Slow, manual/late ack.
                     Posts ledger entries and mutates balances.                
"""

from celery import Celery

from app.config import settings


BROKER_URL = settings.RABBITMQ_URL
RESULT_BACKEND = settings.REDIS_URL



celeryApp = Celery(
    'ledgerline',
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
    include=['app.workers.tasks'],
)




# add exchange and queue declaration to the conf | create this first then 'conf.update' next
celeryApp.config_from_object('app.workers.queues')


celeryApp.conf.update(  
    task_track_started=True,
    
    worker_prefetch_multiplier=1,  
    broker_connection_retry_on_startup=True,

    task_create_missing_queues = False  # wrongly queued tasks go to 'default'
)
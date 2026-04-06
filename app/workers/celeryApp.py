"""
Celery configuration.

Two queues:
  - `authorization`: Fast, default (early) ack. 
                     Checks funds, moves a transaction to 'authorized'.

  - `settlement`   : Slow, manual/late ack.
                     Posts ledger entries and mutates balances.                
"""


import os

from celery import Celery


BROKER_URL = os.environ.get('RABBITMQ_URL', 'amqp://ledgerline:ledgerline@rabbitmq:5672/ledgerline')
RESULT_BACKEND = os.environ.get('REDIS_URL', 'redis://redis:6379/1')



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
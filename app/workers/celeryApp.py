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



celeryApp.conf.update(
    task_routes={
        'app.workers.tasks.authorize_transaction': {'queue': 'authorization'},
        'app.workers.tasks.settle_transaction': {'queue': 'settlement'},
    },

    task_track_started=True,
    worker_prefetch_multiplier=1,  # don't hide backpressure behind client-side prefetch buffering
    broker_connection_retry_on_startup=True
)
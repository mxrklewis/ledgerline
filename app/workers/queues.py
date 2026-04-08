from kombu import Queue, Exchange

# THIS FILE NEEDS TO BE ADDED TO APP.CONF 

default = Exchange(
        name = 'default',
        type = 'direct',
        durable = True
    )


dlx = Exchange(
        name = 'dlx',
        type = 'fanout', # there is only one DLQ - NO NEED for routing key
        durable = True
    )



task_queues = (
    # DLQ [First Queue to be created | fanout so no routing key]
    Queue(
        name = 'dlq',
        exchange = 'dlx',
        durable = True,

        queue_arguments = {}       
    ),


    # default [dump: catches tasks sent to wrong (undeclared) queues | explicitly declared]
    Queue(
        name = 'default',
        exchange = 'default',
        durable = True,

        queue_arguments = {} 
    ),


    # authorization queue
    Queue(
        name = 'authorization',
        exchange = 'default',
        durable = True,

        # no explicit routing key | defaults to {'routing_key': queue name}
        
        queue_arguments = {
            'x-dead-letter-exchange': 'dlx'   # added in all non-dlq queues 
        }
    ),


    # settlement queue
    Queue(
        name = 'settlement',
        exchange = 'default',
        durable = True,
        
        queue_arguments = {
            'x-dead-letter-exchange': 'dlx' 
        }
    )
)



# for tasks in wrongly declared / undeclared queues
task_default_exchange = 'default'

task_default_queue = 'default'
task_default_routing_key = 'default'



# avoids declaring routing keys everywhere | here, think of a task as a worker 
task_routes={
    'app.workers.tasks.authorize_transaction': {'queue': 'authorization'},
    'app.workers.tasks.settle_transaction': {'queue': 'settlement'}
}
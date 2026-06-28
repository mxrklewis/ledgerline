# Ledgerline commands. Run `make` to see the list.

# How to read this file:
#  [ name: ## description   ]  =   a alias name. The ## text is what `make` prints in the list.
#  [    some command        ]  =   The command running underneath. each command line starts with a TAB.
#  [ $(NAME) 			    ]  =   inserts a variable.
#  [ make balance account=x ]  =   passes a value in: sets `account` to x for that run.


COMPOSE = docker compose -f docker-compose.app.yml -f docker-compose.db.yml -f docker-compose.deps.yml
API     = http://localhost:8000


# defaults for values you can pass in. 
# `?=` means "use this unless one is given"
account ?= acct_alice
service ?=
id      ?=



.PHONY: help initialize fresh docs start stop wait restart build ps reset logs trace shell psql redis-cli demo balance transactions install load



help: ## show this list
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'



initialize: build start wait ## build, initialize everything, and wait until it is ready

fresh: reset initialize ## delete the database and initialize clean

docs: ## open the API docs in your browser
	bash scripts/open.sh $(API)/docs



start: ## build and initialize everything in the background
	$(COMPOSE) up -d

stop: ## stop everything, keep the data
	$(COMPOSE) stop

wait: ## wait until the API is ready
	API=$(API) bash scripts/wait.sh



restart: ## restart the API and both workers
	$(COMPOSE) restart api worker-authorization worker-settlement

build: ## rebuild the images without starting
	$(COMPOSE) build



ps: ## show what is running
	$(COMPOSE) ps

reset: ## stop everything and DELETE the database
	$(COMPOSE) down --volumes

env: ## create .env from .env.example if it is missing
	@test -f .env || cp .env.example .env



logs: ## follow the logs (make logs service=api for one service)
	$(COMPOSE) logs --follow --tail=100 $(service)

trace: ## follow one payment through the logs (make trace id=TRANSACTION_ID)
	$(COMPOSE) logs api worker-authorization worker-settlement | grep "transaction_id=$(id)"

shell: ## open a shell inside the API container
	$(COMPOSE) exec api bash

psql: ## open a Postgres prompt
	$(COMPOSE) exec postgres psql --username ledgerline --dbname ledgerline

redis-cli: ## open a Redis prompt
	$(COMPOSE) exec redis redis-cli



install: ## install Python dependencies into your active environment
	pip install --requirement requirements.txt

load: ## run the Locust load test (needs locust and locustfile.py)
	locust -f locustfile.py --host $(API)
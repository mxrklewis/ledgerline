# ADR 001: Modularize Project Structure

## Status
Accepted


## Context
This project's original implementation was a structure which worked for a basic prototype, but was tightly coupled and did not meet modern production grade modularization standards.

- A single `docker-compose.yml` contained all services (app, database, and supporting services ie. Redis, Rabbit MQ and PG Admin) in one file.
- A single FastAPI main file contained the app instance and every endpoint.
- A single file mixed database connection/session setup with SQL Alchemy model definitions.


#### <u> Current Constraints </u>
This collapsed structure made it harder to: 
- Locate specific endpoints or models without reading one large file top to bottom.
- Modify one service (e.g. the database) without touching unrelated compose config.
- Onboard new contributors onto the codebase.
- Extend the API without further bloating a single entrypoint file. 


Small aside but noteworthy: Noticed that the app was using FastAPI's deprecated `@app.on_event("startup")` event handler instead of the current `lifespan` context manager. 


## Decision
Restructure the codebase and split things up by concern:

1. **Docker Compose split into 3 files** <br>
`docker-compose.app.yml` (api and workers), `docker-compose.db.yml` (postgres and pgadmin), `docker-compose.deps.yml` (redis and rabbit mq) so individual services can be reasoned about, configured, and modified independently.

2. **FastAPI app split into `main` + `routers/`** <br>
`main.py` retains only app instantiation and lifespan; endpoints move into a `routers/` directory, starting with a single router file and structured to accommodate additional routers as the API grows.

3. **Database logic split into `initialize` and `models`** <br>
`initialize.py` handles connection/session setup; `models.py` contains only ORM model definitions. These were previously mixed together.

4. **Lifespan migration** <br>
Replaced the deprecated `@app.on_event("startup")` event handler with FastAPI's `lifespan` context manager.

5. **Formatting** <br>
Spacing and formatting adjustments in touched files for legibility, with no accompanying logic changes.


No endpoint behavior changed as part of this restructuring; only where code lives. 
Therefore, no end users will be affected.


## Consequences

#### Positive
- Endpoints, models, and infra config are easier to locate, reason about and change in isolation.
- New contributors can onboard without reading one large file top to bottom.
- The `routers/` structure accommodates future endpoint growth without re-bloating `main.py`.
- The app now aligns with current FastAPI conventions (`lifespan` vs. deprecated `on_startup`).


#### Negative
- More files and directories to navigate for very small changes.
- Contributors need to understand the new layout (compose split, `routers/`, `init`/`models`) rather than a single-file mental model.


#### Neutral
- No behavioral or logic changes were introduced; this is a pure structural refactor plus one convention migration (`lifespan`).
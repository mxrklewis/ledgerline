# ADR 010: Dockerfile Hardening and a Single Shared Image

## Status
Accepted


## Context
The Docker setup worked flawlessly but it had three separate problems. 

First, containers ran as root, because nothing in the Dockerfile said otherwise. For a service that handles payments, that is a bad default. If the application process is ever compromised, the attacker lands inside the container with root permissions and the ability to rewrite the code that is running.

Second, Python's defaults are tuned for a terminal, not a container. Stdout is buffered, so when a process crashes, the last lines of logs, which are usually the ones that explain the crash, can still be sitting in the buffer and never get written. Python also writes `__pycache__` files into the image, which adds size and gives nothing back in a container that starts from a clean filesystem every time.

Third, the API and both Celery worker services each used their own image (api, worker1, worker2). Same codebase, same dependencies, three builds. That is three images to build, store, scan and keep in step, and it leaves room for the API and the workers to quietly drift apart, which matters when both sides import the same task code.


## Decision

The Dockerfile is hardened in four small ways, and one image is built once and used by every service.

### 1. Run as a non-root user, with the code still owned by root
A non-root user is created and execution is switched to it. The code is deliberately left owned by root (no `chown`). The process that runs the code can read and execute it, but it is not the owner and cannot rewrite it. If an attacker gets code running inside the container, they are running as a user that cannot modify the application and does not have root permissions to tamper with the system. That limits the damage. It is not a full sandbox.


### 2. Expose port 8000
`EXPOSE 8000` documents the port the API listens on. It does not publish anything by itself, so the worker services, which share the image, are unaffected.


### 3. `PYTHONUNBUFFERED=1`
Logs are not buffered. After a crash, the final lines are already out instead of being held in a buffer that dies with the process.


### 4. `PYTHONDONTWRITEBYTECODE=1`
Python stops writing `__pycache__` files. The image gets smaller.


### 5. `ledgerline` (One baked image used everywhere)
The API and both worker services run the same image. The main image is built once, and each service differs only in the command it runs with. No more `ledgerline-api`, `legderline-authorization` and `ledgerline-settlement`


## Consequences

#### Positive
- A compromised process has far less to work with. No root, and no write access to the code it is running.
- Crash logs are complete. The lines right before a failure, which are the useful ones, are no longer lost in a buffer.
- Smaller image, with no bytecode files baked in.
- One build instead of three. Faster CI, less registry storage, and one image to scan and patch.
- The API and the workers cannot drift. They run the exact same code and dependencies, so a task signature changed in one place changes everywhere at once.

#### Negative
- API and workers now move together. A change that only affects the workers still produces a new image for all three, and a vulnerability in the image affects all three. Rollouts need to treat them as a set.
- With one image, the start command is the only thing that tells the services apart. It has to be explicit per service, or a worker can end up starting the API.
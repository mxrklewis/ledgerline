#!/usr/bin/env bash
# Waits until the API answers, then says where everything is.
# Used by `make start`. Gives up after WAIT_SECONDS (default 60).
set -u

API="${API:-http://localhost:8000}"
SECONDS_TO_WAIT="${WAIT_SECONDS:-60}"

printf "Waiting for the API"
for _ in $(seq 1 "$SECONDS_TO_WAIT"); do
  if curl -sf "$API/health" > /dev/null; then
    echo
    echo "Ready."
    echo "  API docs   $API/docs"
    echo "  RabbitMQ   http://localhost:15672  (ledgerline / ledgerline)"
    echo "  Try it     make demo"
    exit 0
  fi
  printf "."
  sleep 1
done

echo
echo "The API did not answer within ${SECONDS_TO_WAIT}s. See why with:  make logs service=api"
exit 1

"""
Load generator for Ledgerline.

Usage:
    python tests/load.py create --n 50 --concurrency 20
        Bursts unique transactions (feeds the authorization queue).

    python tests/load.py poll-balance --account-id acct_alice --n 200 --concurrency 50
        Bursts reads against one account's balance. Incident 02/03 trigger:
        run this straddling the cache TTL boundary (every ~30s) so many
        requests miss the cache simultaneously.

    python tests/load.py race --from acct_alice --to acct_bob --amount 100 --n 20
        Fires N concurrent POST /transactions with the SAME idempotency_key,
        same amount, same accounts. Incident 05's trigger: check afterward
        whether GET /transactions returned more than one row for that key.
"""
import argparse
import concurrent.futures
import time
import uuid

import requests

BASE_URL = "http://localhost:8000"


def create_one(_):
    r = requests.post(
        f"{BASE_URL}/transactions",
        json={
            "idempotency_key": str(uuid.uuid4()),
            "from_account_id": "acct_alice",
            "to_account_id": "acct_bob",
            "amount": "10.00",
        },
    )
    return r.status_code, r.elapsed.total_seconds()


def poll_balance_one(account_id):
    r = requests.get(f"{BASE_URL}/accounts/{account_id}/balance")
    return r.status_code, r.elapsed.total_seconds()


def race_one(args_tuple):
    idem_key, from_acct, to_acct, amount = args_tuple
    r = requests.post(
        f"{BASE_URL}/transactions",
        json={
            "idempotency_key": idem_key,
            "from_account_id": from_acct,
            "to_account_id": to_acct,
            "amount": amount,
        },
    )
    return r.status_code, r.json().get("id"), r.elapsed.total_seconds()


def run(fn, arg, n, concurrency):
    start = time.time()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as ex:
        futures = [ex.submit(fn, arg) for _ in range(n)]
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())
    elapsed = time.time() - start

    statuses = [r[0] for r in results]
    latencies = [r[-1] for r in results]
    print(f"n={n} concurrency={concurrency} wall_time={elapsed:.2f}s")
    print(f"status codes: {sorted(set(statuses))}")
    print(f"p50 latency: {sorted(latencies)[len(latencies)//2]:.3f}s")
    print(f"max latency: {max(latencies):.3f}s")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)

    p_create = sub.add_parser("create")
    p_create.add_argument("--n", type=int, default=50)
    p_create.add_argument("--concurrency", type=int, default=20)

    p_poll = sub.add_parser("poll-balance")
    p_poll.add_argument("--account-id", required=True)
    p_poll.add_argument("--n", type=int, default=200)
    p_poll.add_argument("--concurrency", type=int, default=50)

    p_race = sub.add_parser("race")
    p_race.add_argument("--from", dest="from_acct", default="acct_alice")
    p_race.add_argument("--to", dest="to_acct", default="acct_bob")
    p_race.add_argument("--amount", default="100.00")
    p_race.add_argument("--n", type=int, default=20)

    args = parser.parse_args()

    if args.mode == "create":
        run(create_one, None, args.n, args.concurrency)

    elif args.mode == "poll-balance":
        run(poll_balance_one, args.account_id, args.n, args.concurrency)

    elif args.mode == "race":
        shared_key = str(uuid.uuid4())
        payload = (shared_key, args.from_acct, args.to_acct, args.amount)
        results = run(race_one, payload, args.n, args.n)
        distinct_ids = set(r[1] for r in results if r[1])
        print(f"\nshared idempotency_key: {shared_key}")
        print(f"distinct transaction ids created: {len(distinct_ids)} (should be 1)")
        if len(distinct_ids) > 1:
            print("DUPLICATE TRANSACTIONS CREATED — idempotency race reproduced.")
            print(distinct_ids)

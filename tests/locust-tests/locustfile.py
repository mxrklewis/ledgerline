"""
Locust load test for Ledgerline.
"""

import random
import uuid
import requests

from decimal import Decimal
from locust import FastHttpUser, task, between, events

from datetime import datetime


# pool sizing for the one-time setup
N_PLATFORMS = 5
ACCOUNTS_PER_PLATFORM = 8
STARTING_BALANCE = '5000.00'


# the chance that a 'create transaction' task deliberately reuses a recent 
# idempotency key instead of generating a fresh one
# if no scenario like this, set to 0.0
IDEMPOTENCY_REPLAY_PROBABILITY = 0.05


# Populated once at test start, shared read-only across all simulated users.
PLATFORM_POOL = []  # list of {'id': ..., 'api_key': ..., 'accounts': [account_id, ...]}


# Recently-used idempotency keys per platform, for the replay-probability task.
_recent_idempotency_keys = {}  # platform_id -> list[str]



def _headers(api_key):
    return {'Authorization': f'Bearer {api_key}', 
            'Content-Type': 'application/json'}



def _add_time():
    return datetime.now()


@events.test_start.add_listener

def on_test_start(environment, **kwargs):
    """
    Runs once, before simulated users start generating load.
    Creates a small pool of platforms, each with a set of accounts, via plain
    requests (not counted as load-test traffic) so the actual load phase
    has real data to read and write against immediately.
    """

    base_url = environment.host

    print(f'[setup] creating {N_PLATFORMS} platforms x {ACCOUNTS_PER_PLATFORM} accounts against {base_url}')

    for i in range(N_PLATFORMS):

        platform_resp = requests.post(
            f'{base_url}/platforms',
            json={'name': f'Platform {i}', 'email': f'platform{i}-{_add_time()}@mail.com'}, # we use add_time for a unique email
        )

        platform_resp.raise_for_status()
        platform_data = platform_resp.json()

        platform_id = platform_data['id']


        api_key_resp = requests.post(
            f'{base_url}/api-key',
            json={'platform_id': platform_id},
        )

        api_key_resp.raise_for_status()
        api_key_data = api_key_resp.json()

        api_key = api_key_data['raw_key'] 


        account_ids = []

        for j in range(ACCOUNTS_PER_PLATFORM):
            account_resp = requests.post(
                f'{base_url}/accounts',
                json={'owner_name': f'plat00{i}-acct{j}', 
                      'email': f'plat00{i}-acct{j}-{_add_time()}@mail.com',
                      'initial_balance': STARTING_BALANCE
                    },
                headers=_headers(api_key),
            )
            account_resp.raise_for_status()
            account_ids.append(account_resp.json()['id'])


        PLATFORM_POOL.append({'id': platform_id, 'api_key': api_key, 'accounts': account_ids})
        _recent_idempotency_keys[platform_id] = []

    print(f'[setup] done: {len(PLATFORM_POOL)} platforms ready')




class LedgerlineUser(FastHttpUser):
    """
    One simulated caller = one platform's traffic. 
    Each simulated user is pinned to a single platform for its lifetime:
        A platform's backend doesn't call in as a different tenant request to
        request).
    """

    wait_time = between(0.2, 1.5)


    def on_start(self):
        if not PLATFORM_POOL:
            raise RuntimeError("PLATFORM_POOL empty: on_test_start setup didn't run or failed")

        self.platform = random.choice(PLATFORM_POOL)
        self.api_key = self.platform['api_key']
        self.accounts = self.platform['accounts']


    def _two_distinct_accounts(self):
        return random.sample(self.accounts, 2)



    # --- writes ---

    @task(5)

    def create_transaction(self):
        from_acct, to_acct = self._two_distinct_accounts()

        recent = _recent_idempotency_keys[self.platform['id']]


        if recent and random.random() < IDEMPOTENCY_REPLAY_PROBABILITY:
            idem_key = random.choice(recent)

        else:
            idem_key = str(uuid.uuid4())
            recent.append(idem_key)
            if len(recent) > 50:
                recent.pop(0)


        amount = str(Decimal(random.randint(1, 5000)) / 100)  # $0.01–$50.00

        with self.client.post(
            '/transactions',
            json={'idempotency_key': idem_key, 'from_account_id': from_acct, 'to_account_id': to_acct, 'amount': amount,'currency': 'USD'},
            headers=_headers(self.api_key),
            name='/transactions [create]',
            catch_response=True,

        ) as resp:
            # 201 = new transaction created, 200 = idempotent replay returned —
            # both are correct outcomes, don't mark the replay case as a failure.
            if resp.status_code not in (200, 201):
                resp.failure(f'unexpected status {resp.status_code}: {resp.text[:200]}')



    @task(1)

    def create_account(self):
        """
        Occasionally grows a platform's own account pool
        Models new users signing up on a platform over time.
        """

        owner_name = f'dynamic-account-{uuid.uuid4().hex[:8]}'
        owner_email = f'dynamic-account-{uuid.uuid4().hex[:8]}-{_add_time}@mail.com'

        resp = self.client.post(
            '/accounts',
            json={'owner_name': owner_name, 'email': owner_email, 'initial_balance': '0.00'},
            headers=_headers(self.api_key),
            name='/accounts [create]',
        )

        if resp.status_code == 201:
            self.accounts.append(resp.json()['id'])



    # --- reads (weighted higher — this is the realistic traffic shape) ---

    @task(6)

    def check_balance(self):
        account_id = random.choice(self.accounts)
        self.client.get(
            f'/accounts/{account_id}/balance',
            headers=_headers(self.api_key),
            name='/accounts/[id]/balance',
        )


    @task(3)

    def list_transactions(self):
        self.client.get(
            '/transactions',
            headers=_headers(self.api_key),
            params={'limit': 20},
            name='/transactions [list]',
        )


    @task(2)

    def list_accounts(self):
        self.client.get(
            '/accounts',
            headers=_headers(self.api_key),
            name='/accounts [list]',
        )
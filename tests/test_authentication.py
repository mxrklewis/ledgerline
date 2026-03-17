"""
Authentication tests for API Endpoints
"""

import os

from dotenv import load_dotenv

from fastapi.testclient import TestClient

from app.main import app  
from app.dependencies.auth import PREFIX


PROTECTED_ROUTE = '/accounts' 


load_dotenv('.env.test')    # load file before getting variables
VALID_TEST_KEY = os.environ.get('ACTIVE_KEY')
INACTIVE_TEST_KEY = os.environ.get('EXPIRED_KEY')




client = TestClient(app)



def auth_header(key: str) -> dict:
    return {'Authorization': f'Bearer {key}'}



# ---- happy path ------------------------------------------------------------

def test_accepts_request_with_valid_api_key():
    response = client.get(PROTECTED_ROUTE, headers=auth_header(VALID_TEST_KEY))
    assert response.status_code == 200


def test_accepts_valid_key_regardless_of_route_being_called():
    # sanity check the key isn't accidentally scoped to one endpoint
    for route in [PROTECTED_ROUTE, '/transactions']:  # <-- adjust
        response = client.get(route, headers=auth_header(VALID_TEST_KEY))
        assert response.status_code != 401




# ---- missing / malformed header  --------------------------------------------

# returning 403: handled by FastAPI's HTTP Bearer()

def test_rejects_request_with_no_authorization_header():
    response = client.get(PROTECTED_ROUTE)
    assert response.status_code == 403


def test_rejects_request_with_empty_bearer_value():
    response = client.get(PROTECTED_ROUTE, headers={'Authorization': 'Bearer '})
    assert response.status_code == 403


def test_rejects_key_sent_with_wrong_auth_scheme():
    # someone sends 'ApiKey <key>' or 'Basic <key>' instead of 'Bearer <key>'
    response = client.get(PROTECTED_ROUTE, headers={'Authorization': f'ApiKey {VALID_TEST_KEY}'})
    assert response.status_code == 403


def test_rejects_malformed_authorization_header():
    response = client.get(PROTECTED_ROUTE, headers={'Authorization': 'garbage-no-scheme'})
    assert response.status_code == 403




# ---- invalid keys (expired and revoked) -------------------------------------------------

def test_rejects_unknown_api_key():
    response = client.get(PROTECTED_ROUTE, headers=auth_header('totally-made-up-key'))
    assert response.status_code == 401


def test_rejects_revoked_or_expired_api_key():
    response = client.get(PROTECTED_ROUTE, headers=auth_header(INACTIVE_TEST_KEY))
    assert response.status_code == 401


def test_rejects_key_with_unexpected_whitespace():
    # guards against a naive == comparison 
    response = client.get(PROTECTED_ROUTE, headers=auth_header(f' {VALID_TEST_KEY} '))
    assert response.status_code == 401


def test_key_comparison_is_case_sensitive():
    response = client.get(PROTECTED_ROUTE, headers=auth_header(VALID_TEST_KEY.upper()))
    assert response.status_code == 401




# ---- key prefix validation --------------------------------------------------
 
def test_rejects_key_missing_required_prefix():
    # correct KEY | no prefix
    bare_key = VALID_TEST_KEY.removeprefix(PREFIX)
    response = client.get(PROTECTED_ROUTE, headers=auth_header(bare_key))

    assert response.status_code == 401


def test_rejects_key_with_wrong_prefix():
    # correct KEY | wrong prefix
    wrong_prefix_key = "pref_" + VALID_TEST_KEY.removeprefix(PREFIX)
    response = client.get(PROTECTED_ROUTE, headers=auth_header(wrong_prefix_key))

    assert response.status_code == 401
 
 
def test_accepts_key_only_when_prefix_and_body_both_match():
    response = client.get(PROTECTED_ROUTE, headers=auth_header(VALID_TEST_KEY))
    assert response.status_code == 200




# ---- no leakage on failure --------------------------------------------------

def test_error_response_does_not_echo_back_the_submitted_key():
    response = client.get(PROTECTED_ROUTE, headers=auth_header('some-invalid-key'))
    assert 'some-invalid-key' not in response.text


def test_error_response_does_not_leak_valid_key_examples():
    response = client.get(PROTECTED_ROUTE)
    assert VALID_TEST_KEY not in response.text
from shared.auth import create_access_token, verify_token


def test_create_and_verify_token():
    token = create_access_token("alice", "ops_admin")
    payload = verify_token(token)
    assert payload["sub"] == "alice"
    assert payload["role"] == "ops_admin"


def test_token_with_different_roles():
    token = create_access_token("bob", "ops_analyst")
    payload = verify_token(token)
    assert payload["role"] == "ops_analyst"

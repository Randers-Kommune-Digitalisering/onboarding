import main


def test_minimal_userinfo_keeps_identity_and_client_roles_only():
    id_token_claims = {
        'name': 'Test Testsen',
        'email': 'test@example.com',
        'preferred_username': 'test@example.com',
        'resource_access': {
            main.KEYCLOAK_CLIENT_ID: {'roles': ['Admin']},
            'other-client': {'roles': ['x'] * 500},
        },
        'groups': ['g'] * 500,
    }

    assert main._minimal_userinfo(id_token_claims) == {
        'name': 'Test Testsen',
        'email': 'test@example.com',
        'preferred_username': 'test@example.com',
        'roles': ['Admin'],
    }


def test_minimal_userinfo_merges_roles_from_userinfo_endpoint():
    # Keycloak's default client-roles mapper omits roles from the ID token.
    id_token_claims = {'name': 'Test Testsen', 'email': 'test@example.com'}
    endpoint_userinfo = {
        'email': 'test@example.com',
        'resource_access': {main.KEYCLOAK_CLIENT_ID: {'roles': ['Admin', 'Ansvarlig']}},
    }

    user = main._minimal_userinfo(id_token_claims, endpoint_userinfo)

    assert user['roles'] == ['Admin', 'Ansvarlig']
    assert user['name'] == 'Test Testsen'


def test_minimal_userinfo_handles_missing_data():
    assert main._minimal_userinfo(None, None) == {}
    assert main._minimal_userinfo({'email': 'a@b.dk'}, None)['roles'] == []

#!/usr/bin/env bash
# ==============================================================================
# Generate a test Bearer token for Postman or curl testing
# ==============================================================================
set -eo pipefail

cd "$(dirname "$0")/../apps/api"
uv run python -c "
import os, jwt, datetime, uuid
from api.core.config import settings

issuer = settings.auth_issuer or 'gilani-local'
audience = settings.auth_audience or 'gilani-api'
secret = settings.auth_jwt_secret or 'local-dev-jwt-secret-do-not-use-in-production-32chars'

user_id = str(uuid.uuid4())
token = jwt.encode(
    {
        'iss': issuer,
        'aud': audience,
        'sub': user_id,
        'email': 'postman-tester@gilaniai.local',
        'email_verified': True,
        'roles': ['student'],
        'exp': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7),
    },
    secret,
    algorithm='HS256',
)
print('\n======================================================')
print(' GilaniAI Beta — Postman Test Bearer Token')
print('======================================================')
print(f'User ID:   {user_id}')
print(f'Valid for: 7 days')
print('------------------------------------------------------')
print(token)
print('======================================================\n')
print('How to use in Postman:')
print('1. Open your collection settings in Postman')
print('2. Go to Variables tab')
print('3. Paste this value into the \'authToken\' variable')
print('======================================================\n')
"

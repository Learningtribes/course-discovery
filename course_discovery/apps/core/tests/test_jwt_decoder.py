"""Tests for fail_closed_jwt_decode_handler (mirrors platform openedx.core.lib.api.tests.test_jwt_decoder)."""
import time
from unittest import mock

import jwt
from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.utils.module_loading import import_string
from course_discovery.apps.core.jwt_decoder import fail_closed_jwt_decode_handler

HANDLER_PATH = 'course_discovery.apps.core.jwt_decoder.fail_closed_jwt_decode_handler'
LIBRARY_VERIFY = 'edx_rest_framework_extensions.auth.jwt.decoder.verify_jwk_signature_using_keyset'
ISSUER = 'https://lms.example.test/oauth2'
AUDIENCE = 'discovery-test-audience'
SECRET = 'configured-secret-key-for-tests-0123456789'
OTHER_SECRET = 'attacker-controlled-key-for-tests-0123456789'
USERNAME = 'jwt-catalog-user'


def _upstream_verify_without_guard(token, key_set, aud=None, iss=None, verify_signature=True, verify_exp=True):
    """edx-drf-extensions 10.11.0: no empty key set check."""
    options = {
        'verify_signature': verify_signature,
        'verify_exp': verify_exp,
        'verify_aud': bool(aud),
        'verify_iss': bool(iss),
    }
    data = None
    for i in range(0, len(key_set)):
        try:
            algorithms = None
            if key_set[i].key_type == 'RSA':
                algorithms = ['RS256', 'RS512']
            elif key_set[i].key_type == 'oct':
                algorithms = ['HS256']
            data = jwt.decode(
                token, key=key_set[i].key, algorithms=algorithms, issuer=iss, audience=aud, options=options,
            )
            break
        except Exception:  # pylint: disable=broad-except
            if i == len(key_set) - 1:
                raise
    return data


def _claims(**overrides):
    now = int(time.time())
    claims = {'iss': ISSUER, 'aud': AUDIENCE, 'iat': now, 'exp': now + 300, 'username': USERNAME}
    claims.update(overrides)
    return claims


def _configure_jwt_auth(test_case, secret, issuer_overrides=None):
    issuer = {'ISSUER': ISSUER, 'SECRET_KEY': secret, 'AUDIENCE': AUDIENCE}
    if issuer_overrides:
        issuer.update(issuer_overrides)
    jwt_auth = {
        **settings.JWT_AUTH,
        'JWT_DECODE_HANDLER': HANDLER_PATH,
        'JWT_ISSUERS': [issuer],
        'JWT_ISSUER': ISSUER,
        'JWT_AUDIENCE': AUDIENCE,
        'JWT_SECRET_KEY': secret or '',
    }
    override = override_settings(JWT_AUTH=jwt_auth)
    override.enable()
    test_case.addCleanup(override.disable)


class FailClosedJwtDecodeHandlerTests(SimpleTestCase):
    def test_settings_wire_the_handler(self):
        self.assertEqual(import_string(settings.JWT_AUTH['JWT_DECODE_HANDLER']), fail_closed_jwt_decode_handler)

    def test_no_keys_configured_rejects_token(self):
        _configure_jwt_auth(self, secret='')
        token = jwt.encode(_claims(), OTHER_SECRET, algorithm='HS256')

        with self.assertRaisesRegex(jwt.InvalidTokenError, 'No JWT verification keys configured'):
            fail_closed_jwt_decode_handler(token)

    def test_symmetric_token_with_configured_issuer_is_decoded(self):
        _configure_jwt_auth(self, secret=SECRET)
        token = jwt.encode(_claims(), SECRET, algorithm='HS256')

        decoded = fail_closed_jwt_decode_handler(token)

        self.assertEqual(decoded['username'], USERNAME)
        self.assertEqual(decoded['iss'], ISSUER)

    def test_symmetric_token_signed_with_wrong_key_is_rejected(self):
        _configure_jwt_auth(self, secret=SECRET)
        token = jwt.encode(_claims(), OTHER_SECRET, algorithm='HS256')

        with self.assertRaises(jwt.InvalidTokenError):
            fail_closed_jwt_decode_handler(token)

    def test_guard_blocks_unpatched_library_empty_key_bypass(self):
        _configure_jwt_auth(self, secret='')
        token = jwt.encode(_claims(), OTHER_SECRET, algorithm='HS256')
        with mock.patch(LIBRARY_VERIFY, side_effect=_upstream_verify_without_guard):
            with self.assertRaisesRegex(jwt.InvalidTokenError, 'No JWT verification keys configured'):
                fail_closed_jwt_decode_handler(token)

    def test_signature_failure_is_logged_without_the_token(self):
        _configure_jwt_auth(self, secret=SECRET)
        token = jwt.encode(_claims(), OTHER_SECRET, algorithm='HS256')

        with self.assertLogs('course_discovery.apps.core.jwt_decoder', level='WARNING') as logs:
            with self.assertRaises(jwt.InvalidTokenError):
                fail_closed_jwt_decode_handler(token)

        self.assertEqual(len(logs.records), 1)
        self.assertNotIn(token, logs.output[0])
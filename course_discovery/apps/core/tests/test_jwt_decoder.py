"""Tests for fail_closed_jwt_decode_handler (mirrors platform openedx.core.lib.api.tests.test_jwt_decoder)."""
import time

import jwt
from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.utils.module_loading import import_string
from rest_framework_jwt.settings import api_settings

from course_discovery.apps.core.checks import (
    FAIL_CLOSED_JWT_DECODE_HANDLER,
    validate_jwt_decode_handler_setting,
)
from course_discovery.apps.core.jwt_decoder import fail_closed_jwt_decode_handler

HANDLER_PATH = FAIL_CLOSED_JWT_DECODE_HANDLER
ISSUER = 'https://lms.example.test/oauth2'
AUDIENCE = 'discovery-test-audience'
SECRET = 'configured-secret-key-for-tests-0123456789'
OTHER_SECRET = 'attacker-controlled-key-for-tests-0123456789'
USERNAME = 'jwt-catalog-user'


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
        'JWT_PUBLIC_SIGNING_JWK_SET': None,
    }
    override = override_settings(JWT_AUTH=jwt_auth)
    override.enable()
    test_case.addCleanup(override.disable)


class FailClosedJwtDecodeHandlerTests(SimpleTestCase):
    def test_settings_wire_the_handler(self):
        self.assertEqual(import_string(settings.JWT_AUTH['JWT_DECODE_HANDLER']), fail_closed_jwt_decode_handler)

    def test_effective_settings_resolve_to_the_fail_closed_handler(self):
        self.assertEqual(settings.JWT_AUTH['JWT_DECODE_HANDLER'], HANDLER_PATH)
        self.assertIs(api_settings.JWT_DECODE_HANDLER, fail_closed_jwt_decode_handler)

    def test_system_check_accepts_the_fail_closed_handler(self):
        self.assertEqual(validate_jwt_decode_handler_setting(None), [])

    def test_system_check_rejects_an_overridden_handler(self):
        for handler in ('edx_rest_framework_extensions.utils.jwt_decode_handler', None):
            with self.subTest(handler=handler):
                jwt_auth = {**settings.JWT_AUTH, 'JWT_DECODE_HANDLER': handler}
                with override_settings(JWT_AUTH=jwt_auth):
                    errors = validate_jwt_decode_handler_setting(None)
                self.assertEqual([error.id for error in errors], ['course_discovery.apps.core.E004'])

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

    def test_signature_failure_is_logged_without_the_token(self):
        _configure_jwt_auth(self, secret=SECRET)
        token = jwt.encode(_claims(), OTHER_SECRET, algorithm='HS256')

        with self.assertLogs('course_discovery.apps.core.jwt_decoder', level='WARNING') as logs:
            with self.assertRaises(jwt.InvalidTokenError):
                fail_closed_jwt_decode_handler(token)

        self.assertEqual(len(logs.records), 1)
        self.assertNotIn(token, logs.output[0])
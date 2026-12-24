"""
JWT decode handler that fails closed when no verification key is configured.

edx-drf-extensions verifies a JWT by looping over the configured keys. When the key set is empty the loop never
runs and the verification step returns without raising, so a token is accepted without a signature check. This
is not limited to a completely empty configuration: the library tries the asymmetric keys
(``JWT_PUBLIC_SIGNING_JWK_SET``) first, which are empty in every deployment that only configures a symmetric secret.

The guarantee therefore lives here, independent of the installed edx-drf-extensions build: the signature is
verified against the full key set before the library decodes the token and validates its claims.

Temporary: remove once the pinned edx-drf-extensions rejects an empty key set itself. The signature is verified
twice (here and in the library decode), roughly +0.02-0.04 ms per token.
"""
import logging

import jwt
from django.conf import settings
from edx_rest_framework_extensions.auth.jwt.decoder import (
    get_verification_jwk_key_set,
    jwt_decode_handler as library_jwt_decode_handler,
    verify_jwk_signature_using_keyset,
)
from edx_rest_framework_extensions.settings import get_first_jwt_issuer

log = logging.getLogger(__name__)


def fail_closed_jwt_decode_handler(token: str) -> dict:
    """
    Decode and verify ``token``, rejecting it unless a signature check against a configured key succeeds.

    Intended as the ``JWT_AUTH['JWT_DECODE_HANDLER']`` setting. The key set mirrors what the library uses for its
    own verification: the public signing JWK set plus the secret of the first configured issuer.

    Raises:
        jwt.InvalidTokenError: No verification key is configured, or the signature, audience or expiry is invalid.
    """
    jwt_issuer = get_first_jwt_issuer()
    key_set = get_verification_jwk_key_set(
        asymmetric_keys=settings.JWT_AUTH.get('JWT_PUBLIC_SIGNING_JWK_SET'),
        secret_key=jwt_issuer.get('SECRET_KEY'),
    )
    if not key_set:
        log.error('Rejecting JWT: no verification keys are configured (JWT_PUBLIC_SIGNING_JWK_SET, issuer SECRET_KEY).')
        raise jwt.InvalidTokenError('No JWT verification keys configured.')

    audience = jwt_issuer['AUDIENCE']
    try:
        verify_jwk_signature_using_keyset(token, key_set, aud=audience)
    except Exception as exc:  # the library flattens every verification failure the same way
        # Raised out of this block, the library's own failure log is never reached.
        log.warning('Rejecting JWT: signature verification failed (%s).', type(exc).__name__)
        raise jwt.InvalidTokenError('JWT signature verification failed.') from exc

    return library_jwt_decode_handler(token)
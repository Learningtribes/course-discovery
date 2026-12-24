"""Deployment settings validations for Discovery."""
from django.conf import settings
from django.core.checks import Error, Tags, register

FAIL_CLOSED_JWT_DECODE_HANDLER = (
    'course_discovery.apps.core.jwt_decoder.fail_closed_jwt_decode_handler'
)


@register(Tags.security)
def validate_jwt_decode_handler_setting(app_configs, **kwargs):
    """
    Validates that JWT_AUTH keeps the fail-closed decode handler.

    ``production.py`` merges JWT_AUTH from discovery.yml over base.py, so an override carrying
    JWT_DECODE_HANDLER would silently bring back the library handler that accepts tokens without a
    signature check when its key set is empty.
    """
    handler = (getattr(settings, 'JWT_AUTH', None) or {}).get('JWT_DECODE_HANDLER')
    if handler == FAIL_CLOSED_JWT_DECODE_HANDLER:
        return []
    return [
        Error(
            'JWT_AUTH["JWT_DECODE_HANDLER"] is %r, expected %r.' % (handler, FAIL_CLOSED_JWT_DECODE_HANDLER),
            hint='Remove JWT_DECODE_HANDLER from the JWT_AUTH overrides in discovery.yml.',
            id='course_discovery.apps.core.E004',
        )
    ]
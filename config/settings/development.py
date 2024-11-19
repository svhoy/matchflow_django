"""
Django settings for tournament_automation project in development mode

This fill will be automatically used when using `manage.py`.
See `base.py` for basic settings.

For the full list of settings and their values, see
https://docs.djangoproject.com/en/5.1/ref/settings/
"""

from .base import *


DEBUG = True

# for development, we don't need password validation
AUTH_PASSWORD_VALIDATORS = []

ALLOWED_HOSTS = ["192.168.0.101", "localhost", "127.0.0.1", "192.168.0.65"]

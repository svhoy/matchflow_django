"""Settings for local development."""

from .base import *

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

SECRET_KEY = (
	"django-insecure-uf*(4p3lxbk*$@^fa#hnw$ver&v%iehk$63t77cm#y=esa@(bs"
)

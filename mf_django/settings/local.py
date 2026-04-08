"""Settings for local development."""

from .base import *  # noqa

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "10.250.0.98", "10.250.0.103","172.20.10.8"]

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

BTP_CLIENT_IP = "192.168.136.1"

SECRET_KEY = (
	"django-insecure-uf*(4p3lxbk*$@^fa#hnw$ver&v%iehk$63t77cm#y=esa@(bs"
)

LOGGING = {
	"version": 1,
	"disable_existing_loggers": False,
	"formatters": {
		"simple": {
			"format": "%(asctime)s - %(name)s - %(levelname)s: %(message)s",
		},
	},
	"handlers": {
		"console": {
			"class": "logging.StreamHandler",
			"formatter": "simple",
			"level": "DEBUG",
		},
		"file_btpparser": {
			"class": "logging.handlers.RotatingFileHandler",
			"filename": "logs/btp_parser.log",
			"formatter": "simple",
			"encoding": "utf-8",
			"level": "DEBUG",
			"maxBytes": 16000,
			"backupCount": 3,
		},
	},
	"root": {
		"handlers": ["console"],
		"level": "DEBUG",
	},
	"loggers": {
		"btp_connector": {
			"handlers": ["console"],
			"level": "ERROR",
			"propagate": False,
		},
	},
}

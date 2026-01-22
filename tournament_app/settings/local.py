"""Settings for local development."""

from .base import *

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

SECRET_KEY = (
	"django-insecure-uf*(4p3lxbk*$@^fa#hnw$ver&v%iehk$63t77cm#y=esa@(bs"
)

# Logging
LOGGING_CONF = {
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
	"loggers": {
		"main": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"btp_connector.btp_connector": {
			"handlers": ["console", "file_btpparser"],
			"level": "DEBUG",
		},
		"btp_connector.utils.btp_parser": {
			"handlers": ["console", "file_btpparser"],
			"level": "DEBUG",
		},
		"btp_connector.utils.btp_info": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"btp_connector.utils.btp_utils": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"btp_connector.utils.btp_msg": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
	},
}

BTP_CLIENT_IP = "127.0.0.1"

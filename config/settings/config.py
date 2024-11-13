BTP_CLIENT_IP = "127.0.0.1"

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
			"level": "INFO",
		},
		"console_self": {
			"class": "logging.StreamHandler",
			"formatter": "simple",
		},
	},
	"loggers": {
		"main": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"src.btp_connector.btp_connector": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"src.btp_connector.utils.btp_parser": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"src.btp_connector.utils.btp_info": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
		"src.btp_connector.utils.btp_utils": {
			"handlers": ["console"],
			"level": "DEBUG",
		},
	},
}

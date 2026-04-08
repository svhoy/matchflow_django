from btp_connector import BTPConnector
from django.conf import settings


def get_btp_connector():
	"""Lazy load BTPConnector instance."""
	return BTPConnector(settings.BTP_IP)

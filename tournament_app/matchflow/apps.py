import logging

from btp_connector.utils import btp_msg, btp_utils
from django.apps import AppConfig
from django.conf import settings

from .utils import btp_wrapper as btp
from .utils.btp_wrapper import (
	fetch_and_cache_tournament_data,
	set_cache_handler_singleton,
)
from .utils.cache_handler import CacheHandler


class MatchflowConfig(AppConfig):
	name = "tournament_app.matchflow"

	def ready(self):
		# Initialisiere CacheHandler Singleton beim Serverstart
		logger = logging.getLogger(__name__)
		cache_dir = settings.TOURNAMENT_CACHE_DIR
		ttl = settings.TOURNAMENT_CACHE_TTL
		tournament_name = "Tournament"
		from pathlib import Path

		msg = btp.btp_connector.send(
			btp_msg.get_tournament_info_dict(settings.BTP_CLIENT_IP)
		)
		tournament_name = btp_utils.get_tournament_name(msg, underscore=True)

		cache_base = Path(cache_dir)
		if cache_base.exists():
			dirs = sorted([d for d in cache_base.iterdir() if d.is_dir()])
			if dirs:
				tournament_name = dirs[0].name
		handler = CacheHandler(
			tournament_name=tournament_name,
			filename="tournament_data",
			ttl=ttl,
			cache_dir=cache_dir,
		)
		set_cache_handler_singleton(handler)
		if not handler.is_valid():
			logger.info(
				"Kein gültiger Cache vorhanden, hole Turnierdaten vom BTP..."
			)
			fetch_and_cache_tournament_data(handler)
		else:
			logger.info(
				"Cache bereits vorhanden: %s", handler.get_cache_path()
			)

import logging
import sys

from django.apps import AppConfig
from django.conf import settings

from .permissions import ROLE_RESULT_INPUT, ROLE_SPIELE_VIEW
from .utils.btp_wrapper import (
	set_cache_handler_singleton,
)
from .utils.cache_handler import CacheHandler

logger = logging.getLogger(__name__)


class MatchflowConfig(AppConfig):
	name = "mf_django.matchflow"

	def ready(self):
		# Initialisiere CacheHandler Singleton beim Serverstart (OHNE BTP-Aufrufe)
		# BTP-Aufrufe erfolgen erst über den Initialize-Button auf der Startseite

		cache_dir = settings.TOURNAMENT_CACHE_DIR
		ttl = settings.TOURNAMENT_CACHE_TTL
		tournament_name = "Tournament"

		# Vermeide BTP/Netzwerk-Aufrufe bei bestimmten manage.py-Kommandos
		_skip_commands = {
			"migrate",
			"makemigrations",
			"collectstatic",
			"test",
			"shell",
		}
		if len(sys.argv) > 1 and sys.argv[1] in _skip_commands:
			logger.debug(
				"Überspringe Django App-Init wegen manage.py-Kommando: %s",
				sys.argv[1],
			)
			return

		# Erstelle CacheHandler Singleton (ohne BTP-Abfragen beim Start)
		handler = CacheHandler(
			tournament_name=tournament_name,
			filename="tournament_data",
			ttl=ttl,
			cache_dir=cache_dir,
		)
		set_cache_handler_singleton(handler)

		# Prüfe nur, ob bereits gültiger Cache vorhanden ist
		if handler.is_valid():
			logger.info(
				"Gültiger Cache vorhanden: %s", handler.get_cache_path()
			)
		else:
			logger.info(
				"Kein gültiger Cache vorhanden - Benutzer muss initialisieren"
			)

		for role_name in (ROLE_RESULT_INPUT, ROLE_SPIELE_VIEW):
			try:
				from django.contrib.auth.models import Group

				Group.objects.get_or_create(name=role_name)
			except Exception as e:
				logger.warning(
					"Konnte Gruppe %s nicht anlegen: %s",
					role_name,
					e,
				)

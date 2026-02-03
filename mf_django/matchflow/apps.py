import logging
import shutil
import sys
from pathlib import Path

from django.apps import AppConfig
from django.conf import settings

from .utils.btp_wrapper import (
	fetch_and_cache_tournament_data,
	set_cache_handler_singleton,
)
from .utils.cache_handler import CacheHandler

logger = logging.getLogger(__name__)


class MatchflowConfig(AppConfig):
	name = "mf_django.matchflow"

	def ready(self):
		# Initialisiere CacheHandler Singleton beim Serverstart

		cache_dir = settings.TOURNAMENT_CACHE_DIR
		ttl = settings.TOURNAMENT_CACHE_TTL
		tournament_name = "Tournament"

		# Vermeide BTP/Netzwerk-Aufrufe bei bestimmten manage.py-Kommandos (migrate, test, ...)
		_skip_commands = {
			"migrate",
			"makemigrations",
			"collectstatic",
			"test",
			"shell",
		}
		skip_btp = False
		if len(sys.argv) > 1 and sys.argv[1] in _skip_commands:
			skip_btp = True

		# Wenn bereits ein Cache-Basisordner existiert, nimm den ersten Unterordner als Turniername
		cache_base = Path(cache_dir)
		if cache_base.exists():
			dirs = sorted([d for d in cache_base.iterdir() if d.is_dir()])
			if dirs:
				tournament_name = dirs[0].name

		# Erstelle temporären Handler (wird ggf. später durch namensechten Handler ersetzt)
		handler = CacheHandler(
			tournament_name=tournament_name,
			filename="tournament_data",
			ttl=ttl,
			cache_dir=cache_dir,
		)
		set_cache_handler_singleton(handler)

		if skip_btp:
			logger.debug("Überspringe BTP-Abfrage wegen manage.py-Kommando: %s", sys.argv[1])
			return

		# Falls kein gültiger Cache vorhanden ist, hole Turnierdaten vom BTP
		if not handler.is_valid():
			logger.debug(
				"Kein gültiger Cache vorhanden, hole Turnierdaten vom BTP..."
			)
			msg = fetch_and_cache_tournament_data(handler)

			# Falls wir eine Antwort bekommen haben, könnte sich der Turniername geändert haben
			new_name = getattr(handler, "tournament_name", None)
			if new_name and new_name != tournament_name:
				# Erstelle neuen Handler mit dem echten Turniernamen
				new_handler = CacheHandler(
					tournament_name=new_name,
					filename="tournament_data",
					ttl=ttl,
					cache_dir=cache_dir,
				)
				try:
					# Wenn der temporäre Ordner existiert und der Zielordner noch nicht existiert,
					# verschiebe den Ordner (inkl. bereits geschriebener Cache-Datei)
					if handler.tournament_dir.exists() and not new_handler.tournament_dir.exists():
						shutil.move(str(handler.tournament_dir), str(new_handler.tournament_dir))
					# Setze den Singleton auf den neuen Handler
					set_cache_handler_singleton(new_handler)
					handler = new_handler
					logger.info("Cache-Ordner umbenannt/gesetzt auf Turnier: %s", new_name)
				except Exception as e:
					logger.error("Fehler beim Umbenennen des Cache-Ordners: %s", e, exc_info=True)
			elif handler.is_valid():
				logger.info("Cache bereits vorhanden: %s", handler.get_cache_path())
			else:
				logger.warning("Keine Turnierdaten vom BTP erhalten und kein gültiger Cache vorhanden")
		else:
			logger.info(
				"Cache bereits vorhanden: %s", handler.get_cache_path()
			)

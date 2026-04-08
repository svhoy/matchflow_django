import logging
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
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
			logger.debug(
				"Überspringe BTP-Abfrage wegen manage.py-Kommando: %s",
				sys.argv[1],
			)
			return

		# Falls kein gültiger Cache vorhanden ist, starte einen Hintergrund-Thread, der
		# auf die Erreichbarkeit des Django-HTTP-Servers wartet und danach die BTP-Initialisierung ausführt.
		if not handler.is_valid():
			logger.debug(
				"Kein gültiger Cache vorhanden, starte deferred BTP-Init (Polling auf HTTP-Health)..."
			)

			# Vermeide doppeltes Starten beim Entwicklerserver mit Autoreloader
			# (runserver startet zwei Prozesse; das Kind hat RUN_MAIN=='true')
			if (
				"runserver" in sys.argv
				and os.environ.get("RUN_MAIN") != "true"
			):
				logger.debug(
					"Runserver-Autoreloader erkannt; Deferred BTP-Init wird im RUN_MAIN-Prozess gestartet."
				)
				return

			# Konfigurierbare Einstellungen (Defaults)
			health_url = getattr(
				settings, "BTP_INIT_HEALTH_URL", "http://127.0.0.1:8000/"
			)
			timeout = getattr(settings, "BTP_INIT_TIMEOUT", 30)
			poll_interval = getattr(settings, "BTP_INIT_POLL_INTERVAL", 0.5)

			def _deferred_btp_init(handler_ref):
				start_ts = time.time()
				logger.info(
					f"Deferred BTP init scheduled, polling {health_url} for up to {timeout}s"
				)
				while time.time() - start_ts < timeout:
					try:
						with urllib.request.urlopen(
							health_url, timeout=5
						) as resp:
							status = getattr(resp, "status", None)
							# Some Python versions use getcode()
							if status is None:
								status = resp.getcode()
							if status and int(status) == 200:
								logger.info(
									"Django HTTP server erreichbar, starte BTP-Initialisierung..."
								)
								try:
									fetch_and_cache_tournament_data(
										handler_ref
									)
									logger.info(
										"Deferred BTP-Init abgeschlossen (Thread)"
									)
								except Exception:
									logger.exception(
										"Fehler während fetch_and_cache_tournament_data in deferred Thread"
									)
								return
					except Exception as e:
						# Health check nicht erreichbar - debug loggen und erneut versuchen
						logger.debug("Health-Check fehlgeschlagen: %s", e)
						# Kurze Pause vor nächstem Versuch
						time.sleep(poll_interval)
				# Timeout erreicht
				logger.error(
					"BTP-Init timeout nach %ss (Polling %s)",
					timeout,
					health_url,
				)

			thread = threading.Thread(
				target=_deferred_btp_init, args=(handler,), daemon=True
			)
			thread.start()

		else:
			logger.info(
				"Cache bereits vorhanden: %s", handler.get_cache_path()
			)

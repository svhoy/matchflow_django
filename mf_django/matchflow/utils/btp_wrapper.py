import logging
import threading
import time

from btp_connector import BTPConnector
from btp_connector.utils import btp_msg
from django.conf import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_instance = None


def get_connector(host="127.0.0.1", port=9901, password=""):
	"""Return a connected BTP connector instance or None if import/connection fails."""
	global _instance
	with _lock:
		if _instance is None:
			try:
				_instance = BTPConnector(
					host=host, port=port, password=password
				)
				# try to login but don't raise if fails - log and return None
				try:
					_instance.login()
				except Exception as e:
					logger.warning(f"BTP login failed: {e}")
					# keep instance; some connectors might connect on send
			except Exception as e:
				logger.error(
					f"Failed to create BTPConnector: {e}", exc_info=True
				)
				return _instance
		return _instance


def reset_connector():
	global _instance
	with _lock:
		if _instance is not None:
			try:
				_instance.disconnect()
			except Exception:
				pass
			_instance = None


# Cache-Konfiguration aus Django Settings
CACHE_DIR = getattr(settings, "TOURNAMENT_CACHE_DIR", "cache")
CACHE_TTL = getattr(settings, "TOURNAMENT_CACHE_TTL", 30)

# Singleton für den CacheHandler
_cache_handler_singleton = None


def set_cache_handler_singleton(handler):
	global _cache_handler_singleton
	_cache_handler_singleton = handler


def fetch_and_cache_tournament_data(handler):
	"""Hole Turnierdaten vom BTP und speichere sie im CacheHandler"""
	connector = get_connector(
		host=getattr(settings, "BTP_CLIENT_IP", "127.0.0.1"),
		password=getattr(settings, "BTP_CLIENT_PASSWORD", ""),
	)

	if connector is None:
		logger.warning(
			"fetch_and_cache_tournament_data: no connector available"
		)
		return {}

	try:
		msg = connector.send(
			btp_msg.get_tournament_info_dict(
				getattr(settings, "BTP_CLIENT_IP", "127.0.0.1")
			)
		)
		time.sleep(0.5)
		if msg:
			tournament_name = _get_tournament_name_from_data(msg)
			handler.tournament_name = tournament_name
			handler._ensure_dir()
			handler.set(msg)
			logger.info(f"Turnierdaten initial gecached: {tournament_name}")
			return msg
		else:
			logger.warning(
				"Keine Antwort vom BTP-Server erhalten (Initialisierung)"
			)
	except Exception as e:
		logger.error(f"Fehler bei BTP-Initialisierung: {e}", exc_info=True)
	return {}


def _get_tournament_name_from_data(msg):
	"""Extrahiere Turniernamen aus BTP-Daten"""
	try:
		name = btp_utils.get_tournament_name(msg, underscore=True)
		return name
	except (KeyError, TypeError):
		pass
	except Exception as e:
		logger.error(
			f"Fehler beim Extrahieren des Turniernamen: {e}", exc_info=True
		)

	# Fallback
	return "Tournament"


def get_tournament_data():
	"""
	Hole Tournament-Daten vom BTP oder aus dem Cache

	Returns:
		Dictionary mit Tournament-Daten oder None
	"""
	# Nutze immer den Singleton
	global _cache_handler_singleton
	handler = _cache_handler_singleton
	if handler is None:
		logger.error("CacheHandler Singleton nicht initialisiert!")
		return None
	# Schritt 1: Prüfe Cache
	if handler.is_valid():
		cached_data = handler.get()
		if cached_data:
			logger.info(
				f"✓ Turnier-Daten aus Cache geladen (TTL: {CACHE_TTL}s) - {handler.get_cache_path()}"
			)
			return cached_data
		else:
			logger.warning("Cache-Datei existiert aber Daten sind None/leer")
	# Schritt 2: Cache ungültig oder nicht vorhanden -> von BTP abrufen
	logger.info("Cache nicht gültig, frage Turnier-Daten von BTP ab...")
	connector = get_connector(
		host=getattr(settings, "BTP_CLIENT_IP", "127.0.0.1"),
		password=getattr(settings, "BTP_CLIENT_PASSWORD", ""),
	)

	if connector is None:
		logger.warning(
			"get_tournament_data: no connector available, trying fallback cache"
		)
		# Step 3 fallback path below will try expired cache
		cached_data = handler.get()
		if cached_data:
			logger.warning("✓ Nutze abgelaufene Cache-Daten als Fallback")
			return cached_data
		logger.error(
			"✗ Keine Daten verfügbar: BTP nicht erreichbar und kein Cache vorhanden"
		)
		return None

	try:
		msg = connector.send(
			btp_msg.get_tournament_info_dict(
				getattr(settings, "BTP_CLIENT_IP", "127.0.0.1")
			)
		)
		time.sleep(0.5)
		if msg:
			tournament_name = _get_tournament_name_from_data(msg)
			handler.tournament_name = tournament_name
			handler._ensure_dir()
			handler.set(msg)
			logger.info(
				f"✓ Turnier-Daten in Cache gespeichert: {tournament_name}"
			)
			return msg
		else:
			logger.warning("Keine Antwort vom BTP-Server erhalten")
	except Exception as e:
		logger.error(f"Fehler bei BTP-Abfrage: {e}", exc_info=True)
	# Schritt 3: Fallback - Versuche alten Cache zu laden, auch wenn er abgelaufen ist
	logger.warning("Cache abgelaufen, versuche als Fallback...")
	cached_data = handler.get()
	if cached_data:
		logger.warning("✓ Nutze abgelaufene Cache-Daten als Fallback")
		return cached_data
	logger.error(
		"✗ Keine Daten verfügbar: BTP nicht erreichbar und kein Cache vorhanden"
	)
	return None


def get_tournament_data_with_background_refresh():
	"""
	Gibt sofort gecachte Turnierdaten zurück (auch wenn abgelaufen), startet
	aber im Hintergrund eine Aktualisierung vom BTP-Server und aktualisiert den Cache.

	Verhalten:
	- Falls ein Cache-Handler existiert und eine Cache-Datei vorhanden ist,
	  werden die gecachten Daten sofort zurückgegeben (auch wenn TTL abgelaufen).
	- Unabhängig davon wird ein Hintergrund-Thread gestartet, der versucht,
	  frische Daten vom BTP-Server zu holen und den Cache zu aktualisieren.
	- Falls kein Cache vorhanden ist, fällt das Verhalten auf `get_tournament_data()` zurück.

	Returns:
		Cached data dict oder None
	"""
	global _cache_handler_singleton
	handler = _cache_handler_singleton
	if handler is None:
		logger.error("CacheHandler Singleton nicht initialisiert!")
		# Fallback: normale Logik
		return get_tournament_data()

	# Versuche sofort gecachte Daten, auch wenn abgelaufen
	cached = handler.get()

	def _refresh_in_background(handler_ref):
		try:
			logger.debug("Hintergrund-Refresh: versuche BTP-Daten zu holen...")
			fetch_and_cache_tournament_data(handler_ref)
			logger.debug("Hintergrund-Refresh: abgeschlossen")
		except Exception as e:
			logger.exception(f"Fehler beim Hintergrund-Refresh: {e}")

	# Starte Background-Thread nur, wenn keine andere Refresh-Thread läuft
	bg_thread = threading.Thread(
		target=_refresh_in_background, args=(handler,), daemon=True
	)
	bg_thread.start()

	if cached:
		logger.info(
			f"Sofortiger Return von Cache (evtl. abgelaufen): {handler.get_cache_path()}"
		)
		return cached
	# Wenn kein Cache vorhanden, dann normale Logik (kann None zurückgeben)
	return get_tournament_data()


def extract_and_cache_disziplinen(msg):
	"""
	Extrahiert alle Disziplinen (Events) aus den Turnierdaten und speichert sie als disziplinen.json im Cache.
	"""
	# Wenn kein CacheHandler übergeben wurde, nutze den Singleton
	global _cache_handler_singleton
	cache_handler = _cache_handler_singleton
	if cache_handler is None:
		raise RuntimeError("CacheHandler Singleton nicht initialisiert!")

	# Turniername extrahieren und im CacheHandler setzen
	tournament_name = _get_tournament_name_from_data(msg)
	cache_handler.tournament_name = tournament_name
	cache_handler.tournament_dir = cache_handler.cache_dir / tournament_name
	cache_handler.cache_file = (
		cache_handler.tournament_dir / f"{cache_handler.filename}.json"
	)

	disziplinen = []
	if msg and "Result" in msg and "Tournament" in msg["Result"]:
		tournament = msg["Result"]["Tournament"]
		events = tournament.get("Events", {})
		event_list = (
			events.get("Event", []) if isinstance(events, dict) else []
		)
		for event in event_list:
			if isinstance(event, dict):
				eid = event.get("ID")
				name = event.get("Name")
				if eid is not None and name:
					disziplinen.append({"ID": eid, "Name": name})
	cache_handler.set(disziplinen)
	return disziplinen

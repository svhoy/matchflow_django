"""
Cache Handler für Datei-basiertes Caching mit TTL (Time-to-Live)

Jede Cache-Datei (z.B. tournament_data.json, disziplinen.json) wird in einem eigenen Unterordner pro Turnier gespeichert:
	cache/{tournament_name}/{filename}.json

Dies ermöglicht unabhängige Caches für verschiedene Datentypen pro Turnier.
"""

import datetime
import json
import logging
import os
import time
from pathlib import Path

logger = logging.getLogger(__name__)


class CacheHandler:
	"""
	Verwaltet Cache-Dateien mit automatischer Gültigkeit (TTL)

	Beispiel:
		cache = CacheHandler("My Tournament", "tournament_data", ttl=30)

		if cache.is_valid():
			data = cache.get()
		else:
			data = fetch_from_source()
			cache.set(data)
	"""

	def __init__(self, tournament_name, filename, ttl=30, cache_dir=None):
		"""
		Initialisiere Cache-Handler für eine bestimmte Cache-Datei eines Turniers.

		Args:
			tournament_name: Name des Turniers (wird als Unterordner verwendet)
			filename: Name der Cache-Datei (ohne .json, z.B. "tournament_data" oder "disziplinen")
			ttl: Time-to-live in Sekunden (default: 30)
			cache_dir: Basis-Cache-Verzeichnis (default: ./cache relativ zum Projekt)

		Beispiel:
			CacheHandler("MyTournament", "tournament_data")
			→ cache/MyTournament/tournament_data.json
		"""
		if cache_dir is None:
			cache_dir = Path(__file__).parent.parent.parent / "cache"

		self.cache_dir = Path(cache_dir)
		# Jede Turnier-Cache-Datei liegt in eigenem Turnier-Unterordner
		self.tournament_dir = self.cache_dir / tournament_name
		self.cache_file = self.tournament_dir / f"{filename}.json"
		self.ttl = ttl
		self.filename = filename
		self.tournament_name = tournament_name

	def _ensure_dir(self):
		"""
		Erstelle das Turnier-spezifische Cache-Verzeichnis falls nicht vorhanden.
		Beispiel: cache/{tournament_name}/
		"""
		self.tournament_dir.mkdir(parents=True, exist_ok=True)

	def get(self):
		"""
		Lese Daten aus Cache

		Returns:
			Dictionary oder None wenn Datei nicht existiert
		"""
		if not self.cache_file.exists():
			logger.debug(f"Cache-Datei nicht vorhanden: {self.cache_file}")
			return None

		try:
			with open(self.cache_file, encoding="utf-8") as f:
				data = json.load(f)
			logger.debug(
				f"Cache gelesen: {self.filename} ({self.tournament_name})"
			)
			return data
		except (OSError, json.JSONDecodeError) as e:
			logger.error(f"Fehler beim Lesen des Cache: {e}")
			return None

	def set(self, data):
		"""
		Schreibe Daten in Cache

		Args:
			data: Dictionary zum Speichern
		"""
		self._ensure_dir()

		try:

			def default_serializer(obj):
				if isinstance(obj, datetime.datetime):
					return obj.isoformat()
				raise TypeError(f"Type {type(obj)} not serializable")

			with open(self.cache_file, "w", encoding="utf-8") as f:
				json.dump(
					data,
					f,
					indent=2,
					ensure_ascii=False,
					default=default_serializer,
				)
				f.flush()  # Stelle sicher, dass Buffer geleert wird
				os.fsync(f.fileno())  # Schreibe auf Festplatte
			logger.debug(
				f"Cache gespeichert: {self.filename} ({self.tournament_name})"
			)
		except OSError as e:
			logger.error(f"Fehler beim Speichern des Cache: {e}")

	def is_valid(self):
		"""
		Prüfe ob Cache-Datei aktuell ist (nicht älter als TTL)

		Returns:
			bool: True wenn Cache aktuell, False wenn zu alt oder nicht vorhanden
		"""
		if not self.cache_file.exists():
			return False

		try:
			file_age = time.time() - os.path.getmtime(self.cache_file)
			is_valid = file_age < self.ttl

			if not is_valid:
				logger.debug(
					f"Cache abgelaufen: {self.filename} ({file_age:.1f}s > {self.ttl}s)"
				)

			return is_valid
		except OSError as e:
			logger.error(f"Fehler beim Prüfen des Cache: {e}")
			return False

	def clear(self):
		"""Lösche Cache-Datei"""
		if self.cache_file.exists():
			try:
				self.cache_file.unlink()
				logger.debug(
					f"Cache gelöscht: {self.filename} ({self.tournament_name})"
				)
			except OSError as e:
				logger.error(f"Fehler beim Löschen des Cache: {e}")

	def clear_all_for_tournament(self):
		"""Lösche alle Cache-Dateien für dieses Turnier"""
		if self.tournament_dir.exists():
			try:
				for file in self.tournament_dir.glob("*.json"):
					file.unlink()
				logger.debug(
					f"Alle Cache-Dateien gelöscht: {self.tournament_name}"
				)
			except OSError as e:
				logger.error(f"Fehler beim Löschen aller Cache-Dateien: {e}")

	def get_cache_path(self):
		"""
		Gebe den vollständigen Pfad zur Cache-Datei zurück (z.B. für Debugging oder Logging).
		Beispiel: cache/{tournament_name}/{filename}.json
		"""
		return str(self.cache_file)

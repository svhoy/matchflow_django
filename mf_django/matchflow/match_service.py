"""
Service-Modul für Match-Verwaltung und BTP-Integration
Kümmert sich um die Kommunikation mit dem BTP-System
"""

import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from btp_connector import btp_connector
from btp_connector.utils import btp_msg
from django.conf import settings

# Logger für Tournament Automation
logger = logging.getLogger("tournament_automation")

# Globale Variable für die letzte BTP-Antwort
last_reply = None

# Cache für BTP-Daten (nur alle 30 Sekunden abrufen)
_matches_cache = None
_matches_cache_time = 0
_last_btp_query_time = None  # Zeit der letzten BTP-Abfrage
_CACHE_DURATION = 30  # Sekunden


def reply_callback(msg: dict) -> None:
	"""
	Callback-Funktion für BTP-Antworten
	Speichert die empfangene Nachricht in der globalen Variable

	Args:
		msg: Dictionary mit der BTP-Antwort
	"""
	global last_reply
	last_reply = msg


def get_last_btp_query_time() -> datetime | None:
	"""
	Gibt die Zeit der letzten BTP-Abfrage zurück

	Returns:
		datetime oder None wenn noch keine Abfrage stattgefunden hat
	"""
	return _last_btp_query_time


def get_last_reply() -> dict | None:
	"""
	Gibt die zuletzt empfangene BTP-Antwort zurück

	Returns:
		Dictionary mit der letzten BTP-Antwort oder None
	"""
	return last_reply


def get_matches() -> dict | None:
	"""
	Holt alle Match-Informationen vom BTP-Server
	Mit Caching: Nur alle 30 Sekunden wird wirklich abgerufen
	Dazwischen werden gecachte Daten zurückgegeben

	Returns:
		Dictionary mit allen Turnierinformationen (Matches, Courts, Players, etc.)
	"""
	global _matches_cache, _matches_cache_time

	# Prüfe ob Cache noch gültig ist (unter 30 Sekunden alt)
	current_time = time.time()
	if (
		_matches_cache is not None
		and (current_time - _matches_cache_time) < _CACHE_DURATION
	):
		logger.debug(
			f"Using cached matches (age: {current_time - _matches_cache_time:.1f}s)"
		)
		return _matches_cache

	# Cache ist abgelaufen oder leer - neuen Request
	logger.debug("Cache expired or empty, fetching fresh data from BTP...")

	if btp_connector is None or btp_msg is None:
		logger.warning(
			"BTP module not available, returning cached/None without blocking startup"
		)
		return _matches_cache

	# Erstelle neue BTP-Verbindung
	btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
	try:
		btp_conn.login()
	except Exception as e:
		logger.warning(f"BTP login failed: {e}")
		# continue: attempt send may work or fail
	btp_conn.set_reply_callback(reply_callback)

	# Sende Anfrage für Turnierinformationen
	try:
		btp_conn.send(btp_msg.get_tournament_info_dict(settings.BTP_CLIENT_IP))
	except Exception as e:
		logger.warning(f"BTP send failed: {e}")

	# Warte kurz auf die Antwort vom Server
	time.sleep(0.5)

	# Speichere im Cache
	global _last_btp_query_time
	_matches_cache = last_reply
	_matches_cache_time = time.time()
	_last_btp_query_time = datetime.now()

	logger.info(
		f"Fetched fresh data from BTP (cache will expire in {_CACHE_DURATION}s)"
	)
	return last_reply


def send_result(court_id: str, match: dict, winner: int, sets: list) -> None:
	"""
	Sendet ein Match-Ergebnis an den BTP-Server

	Args:
	    court_id: ID des Spielfelds
	    match: Dictionary mit Match-Informationen
	    winner: Gewinner-Team (1 oder 2)
	    sets: Liste von Sätzen, z.B. [[21, 19], [21, 18], [0, 0]]
	"""
	# Importiere btp_connector
	btp_connector_path = (
		Path(__file__).resolve().parent.parent.parent.parent.parent
		/ "btp-connector"
		/ "src"
	)
	if str(btp_connector_path) not in sys.path:
		sys.path.insert(0, str(btp_connector_path))

	# Erstelle neue BTP-Verbindung
	btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
	try:
		btp_conn.login()
	except Exception as e:
		logger.warning(f"BTP login failed: {e}")

	# Erstelle Update-Request
	update_request = btp_msg.get_score_update_dict(
		settings.BTP_CLIENT_IP, btp_conn.unicode_key
	)

	# Setze Court-Informationen
	update_request["Update"]["Tournament"]["Courts"]["Court"] = {
		"ID": court_id,
		"Name": court_id,
		"MatchID": 0,
	}

	# Extrahiere Spieler aus Match (werden separat gesendet)
	players = match.pop("players")
	match.pop("complete", None)
	match.pop("discipline_name", None)

	# Setze Match-Informationen
	update_request["Update"]["Tournament"]["Matches"] = {
		"Match": match,
	}
	update_request["Update"]["Tournament"]["Matches"]["Match"]["Winner"] = (
		winner
	)
	update_request["Update"]["Tournament"]["Matches"]["Match"][
		"ForwardLoser"
	] = True

	# Füge Sätze hinzu (nur wenn beide Scores != -1)
	update_request["Update"]["Tournament"]["Matches"]["Match"]["Sets"] = {
		"Set": []
	}
	for result_set in sets:
		if result_set[0] != -1 and result_set[1] != -1:
			update_request["Update"]["Tournament"]["Matches"]["Match"]["Sets"][
				"Set"
			].append(
				{
					"T1": result_set[0],
					"T2": result_set[1],
				}
			)

	# Aktualisiere LastTimeOnCourt für alle Spieler
	last_time_on_court = datetime.now()
	for team in players:
		for player in team:
			player["LastTimeOnCourt"] = last_time_on_court
			update_request["Update"]["Tournament"]["Players"]["Player"].append(
				player
			)

	# Logge das Update-Request (für Debugging)
	logger.info(f"Sending match result update: {update_request}")

	# Sende das Update an BTP
	try:
		btp_conn.send(update_request)
	except Exception as e:
		logger.error(f"Failed sending update to BTP: {e}")


def check_set_valid(score1: int, score2: int) -> bool:
	"""
	Validiert ein Badminton-Satzergebnis

	Badminton-Regeln:
	- Gewinner braucht mindestens 21 Punkte
	- Gewinner muss mindestens 2 Punkte Vorsprung haben
	- Maximal 30 Punkte möglich (bei 30:29)

	Args:
	    score1: Punkte Team 1
	    score2: Punkte Team 2

	Returns:
	    True wenn das Ergebnis gültig ist, sonst False
	"""
	# 1. Beide Scores müssen ganze Zahlen sein
	if not isinstance(score1, int) or not isinstance(score2, int):
		return False

	# 2. Keine negativen Punkte
	if score1 < 0 or score2 < 0:
		return False

	# 3. Maximal 30 Punkte pro Spieler erlaubt
	if score1 > 30 or score2 > 30:
		return False

	# 4. Einer der Spieler muss mindestens 21 Punkte haben
	if score1 < 21 and score2 < 21:
		return False

	# 5. Punkteabstand und Scores berechnen
	score_diff = abs(score1 - score2)
	winner_score = max(score1, score2)
	loser_score = min(score1, score2)

	# 6. Gewinner muss mindestens 2 Punkte Vorsprung haben
	if score_diff < 2:
		return False

	# 7. Normale Gewinnbedingung: 21 bis 29 Punkte
	if 21 <= winner_score < 30:
		# Zwischen 21 und 29 muss der Gewinner mindestens 2 Punkte Vorsprung haben
		if loser_score >= 20:
			# Ab 20:20 muss genau 2 Punkte Vorsprung sein
			return winner_score == loser_score + 2
		else:
			# Unter 20 Punkten muss der Gewinner genau 21 erreichen
			return winner_score == 21

	# 8. Spezialfall: 30:29 (einzige erlaubte Kombination mit 30)
	if winner_score == 30 and loser_score == 29:
		return True

	# 9. Alles andere ist ungültig
	return False


def get_set_winner(score1: int, score2: int) -> int:
	"""
	Bestimmt den Gewinner eines Satzes

	Args:
	    score1: Punkte Team 1
	    score2: Punkte Team 2

	Returns:
	    1, wenn Team 1 gewinnt, 2,  wenn Team 2 gewinnt
	"""
	return 1 if score1 > score2 else 2


def to_int(value) -> int | None:
	"""
	Konvertiert einen Wert zu Integer, gibt None bei Fehler zurück

	Args:
	    value: Zu konvertierender Wert

	Returns:
	    Integer-Wert oder None bei Fehler
	"""
	try:
		return int(value)
	except (ValueError, TypeError):
		return None

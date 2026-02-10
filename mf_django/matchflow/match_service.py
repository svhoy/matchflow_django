"""
Service-Modul für Match-Verwaltung und BTP-Integration
Kümmert sich um die Kommunikation mit dem BTP-System
"""

import logging
import sys
import time
from datetime import datetime
from pathlib import Path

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


def get_last_btp_query_time() -> datetime:
	"""
	Gibt die Zeit der letzten BTP-Abfrage zurück

	Returns:
		datetime oder None wenn noch keine Abfrage stattgefunden hat
	"""
	return _last_btp_query_time


def get_last_reply() -> dict:
	"""
	Gibt die zuletzt empfangene BTP-Antwort zurück

	Returns:
		Dictionary mit der letzten BTP-Antwort oder None
	"""
	return last_reply


def get_matches() -> dict:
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
	logger.info("Cache expired or empty, fetching fresh data from BTP...")

	# Importiere btp_connector (lazy import mit sys.path manipulation)
	btp_connector_path = (
		Path(__file__).resolve().parent.parent.parent.parent.parent
		/ "btp-connector"
		/ "src"
	)
	if str(btp_connector_path) not in sys.path:
		sys.path.insert(0, str(btp_connector_path))

	from btp_connector import btp_connector
	from btp_connector.utils import btp_msg

	# Erstelle neue BTP-Verbindung
	btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
	btp_conn.login()
	btp_conn.set_reply_callback(reply_callback)

	# Sende Anfrage für Turnierinformationen
	btp_conn.send(btp_msg.get_tournament_info_dict(settings.BTP_CLIENT_IP))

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
	logger.info(
		f"🔵 send_result() aufgerufen für Court {court_id}, Winner: {winner}"
	)

	# Importiere btp_connector
	btp_connector_path = (
		Path(__file__).resolve().parent.parent.parent.parent.parent
		/ "btp-connector"
		/ "src"
	)
	if str(btp_connector_path) not in sys.path:
		sys.path.insert(0, str(btp_connector_path))

	from btp_connector import btp_connector
	from btp_connector.utils import btp_msg

	try:
		# Erstelle neue BTP-Verbindung
		logger.info(
			f"🟢 Erstelle BTP-Verbindung zu {settings.BTP_CLIENT_IP}:9901"
		)
		btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
		logger.info("🔑 Melde mich am BTP-Server an...")
		btp_conn.login()
		logger.info(
			f"✅ Login erfolgreich! Unicode-Key: {btp_conn.unicode_key}"
		)

		# Erstelle Update-Request
		logger.info("📋 Erstelle Update-Request...")
		update_request = btp_msg.get_score_update_dict(
			settings.BTP_CLIENT_IP, btp_conn.unicode_key
		)

		# Setze Court-Informationen
		update_request["Update"]["Tournament"]["Courts"]["Court"] = {
			"ID": court_id,
			"Name": court_id,
			"MatchID": 0,
		}
		logger.info(f"✅ Court-Info gesetzt: {court_id}")

		# Extrahiere Spieler aus Match (werden separat gesendet)
		players = match.pop("players", [])
		match.pop("complete", None)
		match.pop("discipline_name", None)

		# Setze Match-Informationen
		update_request["Update"]["Tournament"]["Matches"] = {
			"Match": match,
		}
		update_request["Update"]["Tournament"]["Matches"]["Match"][
			"Winner"
		] = winner
		update_request["Update"]["Tournament"]["Matches"]["Match"][
			"ForwardLoser"
		] = True
		logger.info(f"✅ Match-Info gesetzt. Winner: {winner}")

		# Füge Sätze hinzu (nur wenn beide Scores != -1)
		update_request["Update"]["Tournament"]["Matches"]["Match"]["Sets"] = {
			"Set": []
		}
		for idx, result_set in enumerate(sets):
			logger.info(f"  Satz {idx + 1}: {result_set[0]}-{result_set[1]}")
			if result_set[0] != -1 and result_set[1] != -1:
				update_request["Update"]["Tournament"]["Matches"]["Match"][
					"Sets"
				]["Set"].append(
					{
						"T1": result_set[0],
						"T2": result_set[1],
					}
				)
		logger.info(
			f"✅ {len(update_request['Update']['Tournament']['Matches']['Match']['Sets']['Set'])} Sätze hinzugefügt"
		)

		# Aktualisiere LastTimeOnCourt für alle Spieler
		last_time_on_court = datetime.now()
		logger.info(
			f"📝 Verarbeite {len(players)} Teams mit insgesamt ? Spielern..."
		)
		for team_idx, team in enumerate(players):
			for player_idx, player in enumerate(team):
				player["LastTimeOnCourt"] = last_time_on_court
				update_request["Update"]["Tournament"]["Players"][
					"Player"
				].append(player)
				logger.info(
					f"  Player hinzugefügt: {player.get('Name', 'Unknown')} (Team {team_idx + 1})"
				)

		logger.info(
			f"✅ {len(update_request['Update']['Tournament']['Players']['Player'])} Spieler hinzugefügt"
		)

		# Logge das komplette Update-Request (für Debugging)
		import json

		logger.debug(
			f"📦 Kompletter Update-Request:\n{json.dumps(update_request, indent=2, default=str)}"
		)

		# Sende das Update an BTP
		logger.info("📤 Sende Update an BTP-Server...")
		btp_conn.send(update_request)
		logger.info("✅ Update erfolgreich an BTP-Server gesendet!")

	except Exception as e:
		logger.error(f"❌ FEHLER in send_result(): {e}", exc_info=True)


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
	    1 wenn Team 1 gewinnt, 2 wenn Team 2 gewinnt
	"""
	return 1 if score1 > score2 else 2


def to_int(value) -> int:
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

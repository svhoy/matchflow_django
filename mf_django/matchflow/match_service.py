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

from .utils.cache_handler import CacheHandler

# Logger für Tournament Automation
logger = logging.getLogger("tournament_automation")

# Globale Variable für die letzte BTP-Antwort
last_reply: dict | None = None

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

	if _last_btp_query_time is None:
		cache = CacheHandler("Tournament", "tournament_data")
		msg = cache.get()
		return datetime.fromisoformat(msg["Updated"])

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
	logger.info("Cache expired or empty, fetching fresh data from BTP...")

	# Importiere btp_connector (lazy import mit sys.path manipulation)
	btp_connector_path = (
		Path(__file__).resolve().parent.parent.parent.parent.parent
		/ "btp-connector"
		/ "src"
	)
	if str(btp_connector_path) not in sys.path:
		sys.path.insert(0, str(btp_connector_path))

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

	try:
		# Erstelle neue BTP-Verbindung
		logger.info(
			f"Erstelle BTP-Verbindung zu {settings.BTP_CLIENT_IP}:9901"
		)
		btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
		logger.info("🔑 Melde mich am BTP-Server an...")
		btp_conn.login()
		logger.info(f"Login erfolgreich! Unicode-Key: {btp_conn.unicode_key}")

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
		logger.info("Sende Update an BTP-Server...")
		btp_conn.send(update_request)
		logger.info("Update erfolgreich an BTP-Server gesendet!")

	except Exception as e:
		logger.error(f"FEHLER in send_result(): {e}", exc_info=True)


def get_active_game_rules():
	"""
	Holt die aktiven Spielregeln aus der Datenbank
	Falls keine aktiven Regeln existieren, werden Standard-Regeln (21 Punkte) verwendet

	Returns:
		Dictionary mit min_points_to_win, max_points_deuce, min_point_difference
	"""
	from .models import GameRules

	try:
		# Versuche aktive Regeln zu finden
		rules = GameRules.objects.filter(is_active=True).first()
		if rules:
			return {
				"min_points_to_win": rules.min_points_to_win,
				"max_points_deuce": rules.max_points_deuce,
				"min_point_difference": rules.min_point_difference,
			}
	except Exception as e:
		logger.warning(f"Fehler beim Laden der Spielregeln: {e}")

	# Fallback auf Standard 21-Punkte-Regeln
	return {
		"min_points_to_win": 21,
		"max_points_deuce": 30,
		"min_point_difference": 2,
	}


def check_set_valid(score1: int, score2: int) -> bool:
	"""
	Validiert ein Badminton-Satzergebnis basierend auf konfigurierten Regeln

	Badminton-Regeln (konfigurierbar):
	- Gewinner braucht mindestens min_points_to_win Punkte (21 oder 15)
	- Gewinner muss mindestens min_point_difference Punkte Vorsprung haben
	- Maximal max_points_deuce Punkte möglich (30 bei 21er, 20 bei 15er)

	Args:
		score1: Punkte Team 1
		score2: Punkte Team 2

	Returns:
		True wenn das Ergebnis gültig ist, sonst False
	"""
	# Hole aktive Regelkonfiguration
	rules = get_active_game_rules()
	min_points = rules["min_points_to_win"]
	max_points = rules["max_points_deuce"]
	min_diff = rules["min_point_difference"]

	# 1. Beide Scores müssen ganze Zahlen sein
	if not isinstance(score1, int) or not isinstance(score2, int):
		return False

	# 2. Keine negativen Punkte
	if score1 < 0 or score2 < 0:
		return False

	# 3. Maximal max_points_deuce Punkte pro Spieler erlaubt
	if score1 > max_points or score2 > max_points:
		return False

	# 4. Einer der Spieler muss mindestens min_points Punkte haben
	if score1 < min_points and score2 < min_points:
		return False

	# 5. Punkteabstand und Scores berechnen
	score_diff = abs(score1 - score2)
	winner_score = max(score1, score2)
	loser_score = min(score1, score2)

	# 6. Gewinner muss mindestens min_point_difference Punkte Vorsprung haben
	if score_diff < min_diff:
		return False

	# 7. Normale Gewinnbedingung: min_points bis (max_points-1) Punkte
	if min_points <= winner_score < max_points:
		# Zwischen min_points und (max_points-1) muss der Gewinner mindestens min_diff Punkte Vorsprung haben
		deuce_threshold = min_points - 1  # 20 bei 21er, 14 bei 15er
		if loser_score >= deuce_threshold:
			# Ab Deuce-Bereich (20:20 oder 14:14) muss genau min_diff Punkte Vorsprung sein
			return winner_score == loser_score + min_diff
		else:
			# Unter Deuce-Bereich muss der Gewinner genau min_points erreichen
			return winner_score == min_points

	# 8. Spezialfall: max_points:(max_points-1) (z.B. 30:29 oder 20:19)
	if winner_score == max_points and loser_score == max_points - 1:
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

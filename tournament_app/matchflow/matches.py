"""
Service-Modul für Match-Verwaltung und Live-Anzeige
Verwaltet die Kommunikation mit BTP und bereitet Match-Daten für die Anzeige auf
"""

import logging
import time

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render

# Logger für Tournament Automation
logger = logging.getLogger(__name__)

# Disziplin-Mapping für BTP-Codes
DISCIPLINE_MAPPING = {
	"JD": "Jungendoppel",
	"MD": "Mädchendoppel",
	"JE": "Jungeneinzel",
	"ME": "Mädcheneinzel",
	"MX": "Gemischtes Doppel",
	"GD": "Gemischtes Doppel",
	"HD": "Herrendoppel",
	"DD": "Damendoppel",
	"HE": "Herreneinzel",
	"DE": "Dameneinzel",
	"MS": "Herreneinzel",
}

# Globale Variable für die letzte BTP-Antwort
last_reply = None


def normalize_discipline_name(discipline_name: str) -> str:
	"""
	Konvertiert BTP-Disziplin-Codes (z.B. "JE U13") in vollständige deutsche Namen mit Altersklasse
	Wenn die discipline_name bereits ein vollständiger Name ist, wird sie zurückgegeben

	Args:
		discipline_name: BTP-Format "CODE ALTER" oder bereits vollständiger Name

	Returns:
		Vollständiger deutscher Disziplin-Name mit Altersklasse (z.B. "Jungeneinzel U13")
	"""
	if not discipline_name:
		return "-"

	# Versuche zu splitten (Format: "JE U13")
	parts = discipline_name.split()
	if len(parts) >= 1:
		code = parts[0].upper()
		# Wenn der Code in unserem Mapping ist, verwende ihn
		if code in DISCIPLINE_MAPPING:
			full_name = DISCIPLINE_MAPPING[code]
			# Wenn es eine Altersklasse gibt, hänge sie an
			if len(parts) > 1:
				age_class = " ".join(parts[1:])
				return f"{full_name} {age_class}"
			return full_name

	# Wenn es nicht im Format "CODE ALTER" ist, ist es wahrscheinlich schon ein vollständiger Name
	return discipline_name


def reply_callback(msg: dict) -> None:
	"""
	Callback-Funktion für BTP-Antworten
	Wird aufgerufen wenn eine Antwort vom BTP-Server empfangen wird

	Args:
		msg: Dictionary mit der BTP-Antwort
	"""
	global last_reply
	last_reply = msg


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
	Erstellt eine neue Verbindung für jeden Request

	Returns:
		Dictionary mit allen Turnierinformationen (Matches, Courts, Players, etc.)
	"""
	# Importiere BTP-Connector (lazy import)
	from btp_connector import btp_connector
	from btp_connector.utils import btp_msg

	# Erstelle neue Verbindung zum BTP-Server (127.0.0.1:9901)
	btp_conn = btp_connector.BTPConnector(settings.BTP_CLIENT_IP, 9901)
	btp_conn.login()
	btp_conn.set_reply_callback(reply_callback)

	# Sende Anfrage für Turnierinformationen
	btp_conn.send(btp_msg.get_tournament_info_dict(settings.BTP_CLIENT_IP))

	# Warte kurz auf die Antwort vom Server
	time.sleep(0.5)

	return last_reply


def _ensure_list(value):
	"""
	Stellt sicher dass der Wert eine Liste ist
	BTP gibt manchmal einzelne Items zurück, manchmal Listen

	Args:
		value: Ein einzelnes Item oder eine Liste

	Returns:
		Liste mit dem/den Item(s), leere Liste wenn None
	"""
	if value is None:
		return []
	if isinstance(value, list):
		return value
	return [value]


def get_on_court_matches(msg: dict) -> dict:
	"""
	Holt alle Matches die aktuell auf Feldern gespielt werden
	Verbindet Match-Daten mit Spieler-Informationen und fügt CourtID hinzu

	Args:
		msg: BTP-Response Dictionary mit Turnierinformationen

	Returns:
		Dictionary: {MatchID: Match-Dict mit Spieler-Informationen und CourtID}
	"""
	from btp_connector.utils import btp_utils

	debug_logger = logging.getLogger("tournament_automation")

	# Extrahiere die Tournament-Daten aus der Response-Struktur
	tournament = msg.get("Result", {}).get("Tournament", {})
	if not tournament:
		debug_logger.warning("✗ Tournament-Daten nicht in msg gefunden!")
		return {}

	try:
		# Hole alle Matches mit Spieler-Daten - UNTERgib die Tournament-Daten!
		# btp_utils erwartet: {"Matches": {...}, "Players": {...}, "Courts": {...}}
		matches = btp_utils.get_matches_with_player(tournament)
		debug_logger.info(f"✓ Total Matches in Turnier: {len(matches)}")
	except Exception as e:
		debug_logger.error(
			f"✗ Fehler in get_matches_with_player: {e}", exc_info=True
		)
		return {}

	# Stelle sicher dass Courts eine Liste ist
	courts = _ensure_list(tournament.get("Courts", {}).get("Court", []))
	debug_logger.info(f"✓ Courts im Turnier: {len(courts)}")

	# Zeige welche Courts welche MatchIDs haben
	courts_with_matches = [
		c.get("Name") for c in courts if c.get("MatchID") is not None
	]
	courts_without_matches = [
		c.get("Name") for c in courts if c.get("MatchID") is None
	]
	debug_logger.info(f"  → Courts mit Match: {courts_with_matches}")
	debug_logger.info(f"  → Courts ohne Match: {courts_without_matches}")

	# Erstelle Index: MatchID -> Match-Dict
	matches_index = btp_utils.make_index(matches, lambda x: x["ID"])

	# Filtere nur Matches die aktuell auf Feldern sind
	on_court_matches = btp_utils.get_matches_on_court(courts, matches_index)
	debug_logger.info(f"✓ On-Court Matches gefunden: {len(on_court_matches)}")

	# Füge CourtID aus den Courts hinzu - genau wie in ergebnis_eingabe()
	# Suche für jedes Match das entsprechende Court und setze die Name als CourtID
	for court in courts:
		match_id_from_court = court.get("MatchID")
		court_name = court.get("Name")  # Das ist die Feldnummer

		if match_id_from_court is not None and court_name is not None:
			# Versuche als Integer Key
			if match_id_from_court in on_court_matches:
				on_court_matches[match_id_from_court]["CourtID"] = court_name
			# Versuche als String Key
			elif str(match_id_from_court) in on_court_matches:
				on_court_matches[str(match_id_from_court)]["CourtID"] = (
					court_name
				)

	return on_court_matches


def get_on_court_matches_dict(msg: dict) -> dict:
	"""
	Alias für get_on_court_matches für Kompatibilität

	Args:
		msg: BTP-Response Dictionary

	Returns:
		Dictionary mit Matches auf Feldern
	"""
	return get_on_court_matches(msg)


def get_on_court_matches_with_names(msg: dict) -> dict:
	"""
	Holt alle Matches auf Feldern und fügt Feld-Namen hinzu
	Normalisiert discipline_name zu vollständigen deutschen Namen

	Args:
		msg: BTP-Response Dictionary mit Turnierinformationen

	Returns:
		Dictionary: {MatchID: Match-Dict mit normalisierter discipline_name}
	"""
	on_court_matches = get_on_court_matches(msg)

	# Verarbeite die Matches - nur Disziplin normalisieren, CourtID behalten
	spiele_with_names = {}
	for match_id, match in on_court_matches.items():
		match_copy = match.copy()

		# Normalisiere discipline_name: "JE U13" -> "Jungeneinzel U13"
		if "discipline_name" in match_copy:
			match_copy["discipline_name"] = normalize_discipline_name(
				match_copy["discipline_name"]
			)

		spiele_with_names[match_id] = match_copy

	return spiele_with_names


def get_upcoming_matches(msg: dict, limit: int = 5) -> list:
	"""
	Holt die nächsten anstehenden Matches (noch nicht auf Feldern)
	Filtert basierend auf MatchID - alle Matches die nicht "on court" sind
	Sortiert nach PlannedTime und zeigt nur Matches mit beiden Spielern

	Args:
		msg: BTP-Response Dictionary mit Turnierinformationen
		limit: Maximale Anzahl der Matches

	Returns:
		Liste von Match-Dictionaries, sortiert nach PlannedTime, mit beiden Spielern
	"""
	from btp_connector.utils import btp_utils

	# Extrahiere Tournament-Daten
	tournament = msg.get("Result", {}).get("Tournament", {})

	# Hole alle Matches mit Spieler-Daten (als Liste)
	all_matches = btp_utils.get_matches_with_player(tournament)

	# Hole Matches die aktuell auf Feldern sind (Dictionary mit MatchID als Key)
	on_court = get_on_court_matches(msg)
	# Konvertiere alle on_court Keys zu Strings für konsistenten Vergleich
	on_court_ids = set(str(key) for key in on_court.keys())

	# Filtere Matches die noch nicht auf Feldern sind und beide Spieler haben
	upcoming = []
	for match in all_matches:
		match_id = str(match.get("MatchID") or match.get("ID") or "")
		# Nur Matches die nicht "on court" sind
		if match_id not in on_court_ids:
			# Nur Matches mit beiden Spielern
			if match.get("players") and len(match["players"]) >= 2:
				upcoming.append(match)

	# Sortiere nach PlannedTime, dann nach MatchID
	def get_sort_key(match):
		time_str = match.get("PlannedTime") or "9999-99-99"
		match_id = int(match.get("MatchID") or match.get("ID") or 0)
		return (str(time_str), match_id)

	upcoming.sort(key=get_sort_key)

	# Gib die ersten X Matches zurück
	return upcoming[:limit]

	upcoming.sort(key=get_sort_key)

	# Gib die ersten X Matches zurück
	return upcoming[:limit]


def get_live_matches_payload() -> dict:
	"""
	Haupt-Funktion für Live-Matches
	Holt alle Matches, fügt Feld-Informationen hinzu und sortiert sie

	Returns:
		Dictionary mit:
			- spiele: Liste von Match-Dictionaries (sortiert nach CourtID)
			- error: Fehlermeldung oder None
	"""
	try:
		# Hole Turnierinformationen vom BTP-Server
		msg = get_matches()
		if not msg:
			return {"spiele": [], "error": "No reply from server"}

		# Hole Matches mit Feld-Namen
		spiele = []
		spiele_with_names = get_on_court_matches_with_names(msg)

		# Konvertiere Dictionary zu Liste und füge MatchID hinzu
		for match_id, match in spiele_with_names.items():
			match_copy = match.copy()
			match_copy["MatchID"] = match_id
			spiele.append(match_copy)

		# Sortiere nach CourtID (numerisch) und dann nach MatchID
		spiele.sort(
			key=lambda m: (
				int(m.get("CourtID", 0))
				if str(m.get("CourtID", "")).isdigit()
				else 0,
				str(m.get("MatchID", "")),
			)
		)

		return {"spiele": spiele, "error": None}

	except Exception as exc:
		# Logge Fehler und gib Fehlermeldung zurück
		logger.exception("Failed to fetch live matches: %s", exc)
		return {"spiele": [], "error": str(exc)}


def spiele_api(request):
	"""
	HTTP-API Endpoint für Live-Matches

	Args:
		request: Django HTTP-Request

	Returns:
		JsonResponse mit Match-Daten
	"""
	return JsonResponse(get_live_matches_payload())


def spiele_uebersicht(request):
	"""
	View für die Live-Matches Seite

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte live_matches.html Template
	"""
	return render(request, "matchflow/live_matches.html")


if __name__ == "__main__":
	# Test/Debug: Gibt Match-Daten aus
	helper = spiele_api()
	print(helper.content)

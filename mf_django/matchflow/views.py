# --- Import für btp_caller_service ---
import hashlib
import json
import logging
import os
import threading
import time

from btp_connector.utils import btp_utils
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from tournament_caller.tournament_caller import Caller

from . import match_service
from . import matches as matches_service
from .utils.btp_wrapper import (
	extract_and_cache_disziplinen,
	get_tournament_data,
	get_tournament_data_with_background_refresh,
)
from .utils.cache_handler import CacheHandler


def meldung_detail(request, event_id):
	"""
	Zeigt alle Spieler, die für die Meldung (Event) mit event_id gemeldet sind.
	"""
	from .utils.btp_wrapper import get_tournament_data

	msg = get_tournament_data()
	players = []
	meldung_name = None
	if msg and "Result" in msg and "Tournament" in msg["Result"]:
		tournament = msg["Result"]["Tournament"]
		events = tournament.get("Events", {})
		event_list = (
			events.get("Event", []) if isinstance(events, dict) else []
		)
		for event in event_list:
			if isinstance(event, dict) and event.get("ID") == event_id:
				meldung_name = event.get("Name")
				break
		entries = tournament.get("Entries", {}).get("Entry", [])
		player_ids = set()
		for entry in entries:
			if entry.get("EventID") == event_id:
				if "Player1ID" in entry:
					player_ids.add(entry["Player1ID"])
				if "Player2ID" in entry:
					player_ids.add(entry["Player2ID"])
		all_players = tournament.get("Players", {}).get("Player", [])
		clubs = tournament.get("Clubs", {}).get("Club", [])
		club_id_to_name = {
			c["ID"]: c["Name"] for c in clubs if "ID" in c and "Name" in c
		}
		id_to_player = {p["ID"]: p for p in all_players if "ID" in p}
		for pid in player_ids:
			if pid in id_to_player:
				p = id_to_player[pid]
				name = f"{p.get('Firstname', '')} {p.get('Lastname', '')}"
				club_ids = p.get("ClubID", [])
				if isinstance(club_ids, int):
					club_ids = [club_ids]
				seen = set()
				unique_club_ids = [
					cid
					for cid in club_ids
					if not (cid in seen or seen.add(cid))
				]
				club_names = [
					club_id_to_name.get(cid, f"Verein {cid}")
					for cid in unique_club_ids
					if cid in club_id_to_name
				]
				club_str = (
					", ".join(club_names) if club_names else "Verein unbekannt"
				)
				players.append({"name": name, "club": club_str, "id": pid})
			else:
				players.append(
					{"name": f"Unbekannt (ID {pid})", "club": "", "id": pid}
				)
	return render(
		request,
		"matchflow/meldung_detail.html",
		{"players": players, "meldung_name": meldung_name},
	)


# Singleton für den Service-Thread
_caller_instance = None
_caller_running = False
_caller_thread = None
_caller_stop_event = threading.Event()


def _run_caller_loop():
	"""Background-Thread für die Caller-Logik - läuft endlos im Hintergrund"""
	global _caller_instance, _caller_running

	try:
		# Initialisiere den Caller einmalig
		msg = get_tournament_data()
		_caller_instance = Caller(
			tournament_name=btp_utils.get_tournament_name(
				msg, underscore=True
			),
			base_dir=settings.BASE_DIR,
			play_audio=True,
		)

	except Exception as e:
		logging.getLogger(__name__).warning(
			f"btp_utils not available when initializing Caller: {e}"
		)

		if btp_utils is None:
			# If we don't have btp_utils, create Caller with fallback name
			name = "UnknownTournament"
			_caller_instance = Caller(
				tournament_name=name,
				base_dir=settings.BASE_DIR,
				play_audio=True,
			)
		else:
			_caller_instance = Caller(
				tournament_name=btp_utils.get_tournament_name(
					msg, underscore=True
				),
				base_dir=settings.BASE_DIR,
				play_audio=True,
			)
		logging.info("✓ Caller initialisiert und läuft im Hintergrund")

	# Haupt-Loop: läuft endlos (solange bis Django beendet wird)
	while not _caller_stop_event.is_set():
		try:
			# Hole aktuelle Turnier-Daten (aus Cache oder BTP)
			msg = get_tournament_data()

			# Nutze die gecachten/aktualisierten Turnierdaten
			if msg and "Result" in msg and "Tournament" in msg["Result"]:
				# Rufe die Check-Methode auf (prüft Matches)
				_caller_instance.check_on_court_matches(msg)

			# Pause - abgestimmt auf Cache-TTL (30s)
			time.sleep(10)

		except Exception as e:
			logging.error(f"Fehler in Caller-Loop: {e}")
			time.sleep(5)  # Bei Fehler länger warten

		finally:
			_caller_running = False
			logging.info("Caller-Thread beendet")


def caller(request):
	global \
		_caller_instance, \
		_caller_running, \
		_caller_thread, \
		_caller_stop_event

	status = "Inaktiv"
	error_msg = ""
	ambelfarbe = "red"
	live_matches = []

	# Hole Daten mit Cache (sofortiger Cache-Return, Hintergrund-Refresh startet)
	msg = get_tournament_data_with_background_refresh()

	if request.method == "POST":
		action = request.POST.get("action")
		if action == "start" and not _caller_running:
			# Starte Caller-Thread mit der Caller-Klasse direkt
			_caller_stop_event.clear()
			_caller_thread = threading.Thread(
				target=_run_caller_loop, daemon=True
			)
			_caller_thread.start()
			_caller_running = True

		elif action == "stop" and _caller_running:
			# Stoppe den Caller-Thread
			_caller_stop_event.set()
			if _caller_thread and _caller_thread.is_alive():
				_caller_thread.join(timeout=2)
			_caller_running = False

	# Status basierend auf _caller_running bestimmen
	if _caller_running:
		status = "Gestartet (läuft)"
		ampelfarbe = "green"
	else:
		status = "Inaktiv"
		ampelfarbe = "red"

	# Lade aktuelle Matches für 2. Aufruf-Funktion (mit Cache)
	try:
		# Verwende bereits geladenes 'msg' (Cache-Ergebnis), statt erneut synchron zu holen
		msg = get_tournament_data_with_background_refresh()
		logger = logging.getLogger(__name__)
		if msg:
			logger.info(
				f"✓ Turnierdaten geladen. Top-Keys: {list(msg.keys())[:5]}"
			)
			logger.info(
				f"✓ Result.Tournament.Keys: {
					list(msg.get('Result', {}).get('Tournament', {}).keys())
				}"
			)
			spiele_with_names = (
				matches_service.get_on_court_matches_with_names(msg)
			)
			logger.info(f"✓ Matches gefunden: {len(spiele_with_names)}")

			for match_id, match in spiele_with_names.items():
				match_copy = match.copy()
				match_copy["MatchID"] = match_id

				# Formatiere Team-Namen
				team1 = team2 = "-"
				players1 = []
				players2 = []

				if match.get("players"):
					# Team 1
					if len(match["players"][0]) == 1:
						team1 = f"{match['players'][0][0]['Firstname']} {
							match['players'][0][0]['Lastname']
						}"
						players1 = [match["players"][0][0]]
					else:
						team1 = f"{match['players'][0][0]['Firstname']} {
							match['players'][0][0]['Lastname']
						} & {match['players'][0][1]['Firstname']} {
							match['players'][0][1]['Lastname']
						}"
						players1 = list(match["players"][0])

					# Team 2
					if len(match["players"][1]) == 1:
						team2 = f"{match['players'][1][0]['Firstname']} {
							match['players'][1][0]['Lastname']
						}"
						players2 = [match["players"][1][0]]
					else:
						team2 = f"{match['players'][1][0]['Firstname']} {
							match['players'][1][0]['Lastname']
						} & {match['players'][1][1]['Firstname']} {
							match['players'][1][1]['Lastname']
						}"
						players2 = list(match["players"][1])

				match_copy["team1_display"] = team1
				match_copy["team2_display"] = team2
				match_copy["players1"] = players1
				match_copy["players2"] = players2

				live_matches.append(match_copy)

			# Sortiere nach CourtID
			live_matches.sort(
				key=lambda m: (
					int(m.get("CourtID", 0))
					if str(m.get("CourtID", "")).isdigit()
					else 0
				)
			)
	except Exception as e:
		logging.error(f"Fehler beim Laden der Live-Matches: {e}")

	return render(
		request,
		"matchflow/caller.html",
		{
			"status": status,
			"error": error_msg,
			"log": "",
			"ampelfarbe": ampelfarbe,
			"live_matches": live_matches,
		},
	)


def tts_test(request):
	"""
	TTS Test View
	Generiert Audio aus eingegebenem Text mit Piper TTS

	Args:
		request: Django HTTP-Request

	Returns:
		Audio-Datei zum Abspielen
	"""
	if request.method == "POST":
		text = request.POST.get("text", "").strip()

		if not text:
			return JsonResponse({"error": "Text ist leer"}, status=400)

		try:
			import io
			import wave

			from piper import PiperVoice, SynthesisConfig

			# Lade Piper Voice
			base_dir = os.path.dirname(os.path.abspath(__file__))
			onnx_path = os.path.join(
				base_dir,
				"../../../tournament_caller/src/tournament_caller/static/de_DE-thorsten-high.onnx",
			)

			if not os.path.exists(onnx_path):
				return JsonResponse(
					{"error": f"Voice-Datei nicht gefunden: {onnx_path}"},
					status=400,
				)

			voice = PiperVoice.load(onnx_path)
			syn_config = SynthesisConfig(
				volume=1.5,
				length_scale=1.0,
				noise_scale=0.5,
				noise_w_scale=0.5,
				normalize_audio=False,
			)

			# Generiere Audio im Memory
			audio_buffer = io.BytesIO()
			with wave.open(audio_buffer, "wb") as wav_file:
				wav_file.setnchannels(1)
				wav_file.setsampwidth(2)
				wav_file.setframerate(44100)
				voice.synthesize_wav(text, wav_file, syn_config)

			audio_buffer.seek(0)

			# Gib Audio-Datei zurück
			response = HttpResponse(
				audio_buffer.read(), content_type="audio/wav"
			)
			response["Content-Disposition"] = 'inline; filename="tts_test.wav"'
			return response

		except Exception as e:
			return JsonResponse({"error": f"TTS-Fehler: {str(e)}"}, status=500)

	return JsonResponse({"error": "POST-Request erforderlich"}, status=400)


"""
Views für die MatchFlow Tournament App
Behandelt alle HTTP-Requests und gibt entsprechende Responses zurück
"""

# Cache für letztes gerendertes Spiele-Fragment
_last_spiele_hash = None


def _build_spiele_payload(msg):
	"""
	Erstellt das Payload für die Match-Liste

	Args:
		msg: BTP-Antwort oder None

	Returns:
		Dictionary mit "spiele" und "error"
	"""
	# Falls keine BTP-Antwort vorhanden ist, liefere einen Fehlerzustand
	if not msg:
		return {
			"spiele": [],
			"error": "Keine Verbindung zum BTP-Server",
		}

	try:
		# Extrahiere alle Matches auf den Feldern inkl. Spielernamen
		spiele_with_names = matches_service.get_on_court_matches_with_names(
			msg
		)

		# Formatiere Spieler-Namen für jedes Match
		spiele = []
		for match_id, match in spiele_with_names.items():
			match_copy = match.copy()
			match_copy["MatchID"] = match_id

			# Formatiere Team-Namen (Singles oder Doppel)
			team1 = team2 = "-"
			if match.get("players"):
				# Team 1
				if len(match["players"][0]) == 1:
					team1 = f"{match['players'][0][0]['Firstname']} {
						match['players'][0][0]['Lastname']
					}"
				else:
					team1 = f"{match['players'][0][0]['Firstname']} {
						match['players'][0][0]['Lastname']
					} & {match['players'][0][1]['Firstname']} {
						match['players'][0][1]['Lastname']
					}"

				# Team 2
				if len(match["players"][1]) == 1:
					team2 = f"{match['players'][1][0]['Firstname']} {
						match['players'][1][0]['Lastname']
					}"
				else:
					team2 = f"{match['players'][1][0]['Firstname']} {
						match['players'][1][0]['Lastname']
					} & {match['players'][1][1]['Firstname']} {
						match['players'][1][1]['Lastname']
					}"

			match_copy["team1_display"] = team1
			match_copy["team2_display"] = team2

			# Extrahiere nur Stunde:Minute aus StartTime
			# Format: "2025-09-12T11:44:10.929000" -> "11:44"
			start_time = match.get("StartTime") or match.get("PlannedTime")
			display_time = "-"
			if start_time:
				time_str = str(start_time)
				try:
					# Trenne Datum und Zeit (Format: "2025-09-12T11:44:10.929000")
					if "T" in time_str:
						time_part = time_str.split("T")[1]  # "11:44:10.929000"
					elif " " in time_str:
						time_part = time_str.split(" ")[1]  # "11:44:10.929000"
					else:
						time_part = time_str

					# Extrahiere hh:mm
					hh_mm = ":".join(time_part.split(":")[0:2])  # "11:44"
					display_time = hh_mm
				except:
					display_time = "-"

			match_copy["display_time"] = display_time

			spiele.append(match_copy)

		# Sortiere nach CourtID (numerisch) und als Fallback nach MatchID
		spiele.sort(
			key=lambda m: (
				int(m.get("CourtID", 0))
				if str(m.get("CourtID", "")).isdigit()
				else 0,
				str(m.get("MatchID", "")),
			)
		)

		# Erfolgs-Payload ohne Fehler
		return {
			"spiele": spiele,
			"error": None,
		}

	# Fehler beim Verarbeiten der Daten -> Fehlerzustand zurückgeben
	except Exception as e:
		return {
			"spiele": [],
			"error": str(e),
		}


def index(request):
	"""
	Hauptseite der Anwendung
	Zeigt die Navigation zu allen verfügbaren Features
	Zeigt auch den Caller-Status mit Ampel-Anzeige

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte index.html Template
	"""
	# Zeige Caller-Status
	caller_status = "Inaktiv"
	ampelfarbe = "red"
	if _caller_running:
		caller_status = "Gestartet (läuft)"
		ampelfarbe = "green"

	# Bestimme BTP-Status basierend auf letzter Abfrage und Cache-Verfügbarkeit
	import datetime
	from pathlib import Path

	from django.conf import settings

	from .utils import btp_wrapper
	from .utils.btp_wrapper import set_cache_handler_singleton
	from .utils.cache_handler import CacheHandler

	# Letzte BTP-Antwort / Query-Zeit
	last_reply = None
	last_query = None
	try:
		last_reply = match_service.get_last_reply()
		last_query = match_service.get_last_btp_query_time()
	except Exception:
		last_reply = None
		last_query = None

	# Default: rot (keine Verbindung)
	btp_ampelfarbe = "red"
	btp_status = "Keine Verbindung zum BTP-Server"

	# Entscheide Status: grün = frische Antwort, gelb = kein frisches BTP aber Cache vorhanden, rot = nichts
	now = datetime.datetime.now()
	ok_seconds = getattr(settings, "BTP_STATUS_OK_SECONDS", 60)
	# Sammle vorhandene Cache-Turniere
	cache_dir = Path(getattr(settings, "TOURNAMENT_CACHE_DIR", "cache"))
	tournament_folders = []
	if cache_dir.exists():
		for p in sorted(cache_dir.iterdir()):
			if p.is_dir():
				tournament_folders.append(p.name)

	if last_reply and last_query:
		# Wenn letzte Abfrage innerhalb OK-Intervall war → grün
		try:
			age = (now - last_query).total_seconds()
			if age <= ok_seconds:
				btp_ampelfarbe = "green"
				btp_status = (
					f"Verbunden (letzte Abfrage: {last_query.isoformat()})"
				)
			else:
				btp_ampelfarbe = "yellow"
				btp_status = f"Letzte Abfrage: {last_query.isoformat()} (älter als {ok_seconds}s)"
		except Exception:
			btp_ampelfarbe = "yellow"
			btp_status = "Verbindung unzuverlässig"
	else:
		# Keine frische BTP-Antwort
		if tournament_folders:
			btp_ampelfarbe = "yellow"
			btp_status = "Keine Verbindung, Cache-Fallback verfügbar"
		else:
			btp_ampelfarbe = "red"
			btp_status = "Keine Verbindung und kein Cache vorhanden"

	# Aktuell gesetztes Cache-Turnier (falls vorhanden)
	current_selected = None
	try:
		handler = btp_wrapper._cache_handler_singleton
		if handler is not None:
			current_selected = getattr(handler, "tournament_name", None)
	except Exception:
		current_selected = None

	# POST: Auswahl eines Cache-Fallbacks setzen (nur wenn BTP nicht grün)
	if request.method == "POST":
		selected = request.POST.get("cache_tournament")
		if selected:
			# Nur erlauben, wenn BTP nicht aktuell verbunden ist
			if btp_ampelfarbe != "green":
				# Erstelle neuen CacheHandler für das ausgewählte Turnier
				ttl = getattr(settings, "TOURNAMENT_CACHE_TTL", 30)
				cache_dir_setting = getattr(
					settings, "TOURNAMENT_CACHE_DIR", "cache"
				)
				h = CacheHandler(
					tournament_name=selected,
					filename="tournament_data",
					ttl=ttl,
					cache_dir=cache_dir_setting,
				)
				set_cache_handler_singleton(h)
				current_selected = selected

	return render(
		request,
		"matchflow/index.html",
		{
			"caller_status": caller_status,
			"ampelfarbe": ampelfarbe,
			"btp_status": btp_status,
			"btp_ampelfarbe": btp_ampelfarbe,
			"tournament_folders": tournament_folders,
			"current_selected": current_selected,
		},
	)


def urkunden(request):
	"""
	Urkunden-Seite
	Zeigt die Turnier-Urkunden an

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte urkunden.html Template
	"""
	return render(request, "matchflow/urkunden.html")


def naechste_spiele(request):
	"""
	Nächste Spiele Anzeige
	Zeigt die nächsten 5 anstehenden Matches

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte naechste_spiele.html Template
	"""
	msg = get_tournament_data_with_background_refresh()

	if not msg:
		return render(
			request,
			"matchflow/naechste_spiele.html",
			{
				"spiele_nächste": [],
				"spiele_weitere": [],
				"error": "Keine Verbindung zum BTP-Server",
			},
		)

	try:
		# Hole die nächsten 6 Matches
		upcoming = matches_service.get_upcoming_matches(msg, limit=9)

		# Formatiere die Spiele mit Spielernamen
		spiele = []
		for match in upcoming:
			match_copy = match.copy()

			# Formatiere Team-Namen
			team1 = team2 = "-"
			if match.get("players"):
				if len(match["players"][0]) == 1:
					team1 = f"{match['players'][0][0]['Firstname']} {
						match['players'][0][0]['Lastname']
					}"
				else:
					team1 = f"{match['players'][0][0]['Firstname']} {
						match['players'][0][0]['Lastname']
					} & {match['players'][0][1]['Firstname']} {
						match['players'][0][1]['Lastname']
					}"

				if len(match["players"][1]) == 1:
					team2 = f"{match['players'][1][0]['Firstname']} {
						match['players'][1][0]['Lastname']
					}"
				else:
					team2 = f"{match['players'][1][0]['Firstname']} {
						match['players'][1][0]['Lastname']
					} & {match['players'][1][1]['Firstname']} {
						match['players'][1][1]['Lastname']
					}"

			match_copy["team1_display"] = team1
			match_copy["team2_display"] = team2

			start_time = match.get("StartTime") or match.get("PlannedTime")
			display_time = "-"
			if start_time:
				time_str = str(start_time)
				try:
					# Trenne Datum und Zeit (Format: "2025-09-12T11:44:10.929000")
					if "T" in time_str:
						time_part = time_str.split("T")[1]  # "11:44:10.929000"
					elif " " in time_str:
						time_part = time_str.split(" ")[1]  # "11:44:10.929000"
					else:
						time_part = time_str

					# Extrahiere hh:mm
					hh_mm = ":".join(time_part.split(":")[0:2])  # "11:44"
					display_time = hh_mm
				except:
					display_time = "-"

			match_copy["display_time"] = display_time

			spiele.append(match_copy)

		# Teile in zwei Gruppen: nächste 3 und weitere 3
		spiele_nächste = spiele[:3]
		spiele_weitere = spiele[3:9]

		return render(
			request,
			"matchflow/naechste_spiele.html",
			{
				"spiele_nächste": spiele_nächste,
				"spiele_weitere": spiele_weitere,
				"error": None,
				"last_btp_query_time": match_service.get_last_btp_query_time(),
			},
		)

	except Exception as e:
		return render(
			request,
			"matchflow/naechste_spiele.html",
			{"spiele": [], "error": str(e)},
		)


def spiele_uebersicht(request):
	"""
	Felder-Übersicht
	Zeigt alle Spiele auf den Feldern an (ohne Ergebnis-Eingabe)

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte felder.html Template mit Match-Daten
	"""
	# Hole Match-Daten wie bei live_matches (mit Cache)
	msg = get_tournament_data_with_background_refresh()
	payload = _build_spiele_payload(msg)
	payload["last_btp_query_time"] = match_service.get_last_btp_query_time()
	print(payload)
	return render(request, "matchflow/felder.html", payload)


def live_matches(request):
	"""
	Live-Matches Anzeige (Component-basiert mit HTMX)
	Neue Version mit dynamischen Komponenten-Updates

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte live_matches.html Template mit HTMX-Integration
	"""
	# Initiale Daten serverseitig rendern,
	# damit die Seite beim Laden direkt gefüllt ist (mit Cache)
	msg = get_tournament_data_with_background_refresh()
	context = _build_spiele_payload(msg)
	context["last_btp_query_time"] = match_service.get_last_btp_query_time()
	return render(request, "matchflow/live_matches.html", context)


def spiele_list(request):
	"""
	HTMX-Endpoint für Match-List Komponente
	Wird alle 30 Sekunden aufgerufen für automatische Updates
	Rendert nur die Match-Cards, nicht die ganze Seite

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte match_list.html Template Fragment
	"""
	from . import match_service as ms

	global _last_spiele_hash

	# HTMX Load/Refresh sollen immer initial Inhalte liefern
	hx_request = request.headers.get("HX-Request", "")
	hx_trigger_name = request.headers.get("HX-Trigger-Name", "")
	hx_trigger = request.headers.get("HX-Trigger", "")
	force_render = (
		hx_request != "true"
		or hx_trigger_name in ("load", "refresh")
		or hx_trigger in ("load", "refresh")
	)

	# Hole alle Matches (kann gecacht sein)
	msg = get_tournament_data_with_background_refresh()
	payload = _build_spiele_payload(msg)

	# Prüfe ob sich etwas geändert hat (Hashvergleich)
	payload_hash = hashlib.sha256(
		json.dumps(
			payload, sort_keys=True, ensure_ascii=False, default=str
		).encode("utf-8")
	).hexdigest()
	if payload_hash == _last_spiele_hash and not force_render:
		response = HttpResponse(status=204)
	else:
		# Cache aktualisieren und HTML-Fragment zurückgeben
		_last_spiele_hash = payload_hash
		response = render(
			request, "matchflow/components/match_list.html", payload
		)

	# Füge Zeitstempel der letzten BTP-Abfrage als Header hinzu
	last_query_time = ms.get_last_btp_query_time()
	if last_query_time:
		response["X-Last-BTP-Query"] = last_query_time.isoformat()

	return response

	return JsonResponse(matches_service.get_live_matches_payload())


def ergebnis_eingabe(request, CourtID):
	"""
	Ergebnis-Eingabe für ein bestimmtes Feld
	GET: Zeigt das Eingabeformular
	POST: Validiert und sendet das Ergebnis an BTP

	Args:
		request: Django HTTP-Request
		CourtID: ID des Spielfelds

	Returns:
		GET: 	Gerenderte ergebnis.html Template mit Formular
		POST: 	Redirect zur Spiele-Übersicht bei Erfolg,
				sonst Formular mit Fehlermeldung
	"""
	# Hole aktuelle Match-Daten vom BTP-Server (mit Cache)
	msg = get_tournament_data()

	# Extrahiere Tournament-Daten aus der Response
	tournament = msg.get("Result", {}).get("Tournament", {}) if msg else {}

	# Stelle sicher dass Courts eine Liste ist
	# (BTP gibt manchmal nur ein Objekt zurück)
	courts_raw = tournament.get("Courts", {}).get("Court", [])
	courts = (
		courts_raw
		if isinstance(courts_raw, list)
		else [courts_raw]
		if courts_raw
		else []
	)

	# Hole alle Matches die aktuell auf Feldern gespielt werden -
	# mit vollständigen Spielerdaten!
	on_court_matches = matches_service.get_on_court_matches_with_names(msg)

	# Finde das entsprechende Feld und Match anhand der CourtID (Court Name, z.B. "03")
	court = next(
		(c for c in courts if str(c.get("Name", "")) == str(CourtID)), None
	)

	# Versuche das Match mit verschiedenen Key-Varianten zu finden
	match = {}
	if court and "MatchID" in court:
		match_id = court["MatchID"]
		# Suche das Match mit allen möglichen Key-Varianten
		# Die on_court_matches können Integer oder String Keys haben,
		# je nach BTP-Antwort
		for key in [
			match_id,
			str(match_id),
			int(match_id)
			if isinstance(match_id, str) and match_id.isdigit()
			else None,
		]:
			if key is not None and key in on_court_matches:
				match = on_court_matches[key]
				break

	error = None
	error_set = None  # Welcher Satz hat einen Fehler (1, 2 oder 3)

	# Eingegebene Werte (leer bei GET-Request)
	form_data = {}

	# POST: Verarbeite die Ergebnis-Eingabe
	if request.method == "POST":
		# Extrahiere die Satz-Ergebnisse aus dem POST-Request
		sets = [
			[
				match_service.to_int(request.POST.get("s11")),
				match_service.to_int(request.POST.get("s12")),
			],
			[
				match_service.to_int(request.POST.get("s21")),
				match_service.to_int(request.POST.get("s22")),
			],
			[
				match_service.to_int(request.POST.get("s31")),
				match_service.to_int(request.POST.get("s32")),
			],
		]

		# Speichere eingegebene Werte für die Anzeige bei Fehler
		form_data = {
			"s11": request.POST.get("s11", ""),
			"s12": request.POST.get("s12", ""),
			"s21": request.POST.get("s21", ""),
			"s22": request.POST.get("s22", ""),
			"s31": request.POST.get("s31", ""),
			"s32": request.POST.get("s32", ""),
		}

		# Validiere jeden Satz
		if not match_service.check_set_valid(sets[0][0], sets[0][1]):
			error = "Bitte korrigiere das Ergebnis von Satz 1!"
			error_set = 1
		elif not match_service.check_set_valid(sets[1][0], sets[1][1]):
			error = "Bitte korrigiere das Ergebnis von Satz 2!"
			error_set = 2
		elif (
			sets[2][0] is not None
			and sets[2][1] is not None
			and not match_service.check_set_valid(sets[2][0], sets[2][1])
		):
			error = "Bitte korrigiere das Ergebnis von Satz 3!"
			error_set = 3
		else:
			# Prüfe ob Satz 3 nötig ist (1:1 nach zwei Sätzen)
			winner_score = match_service.get_set_winner(
				sets[0][0], sets[0][1]
			) + match_service.get_set_winner(sets[1][0], sets[1][1])
			if winner_score == 3 and (
				sets[2][0] is None or sets[2][1] is None
			):
				error = "Bei 1:1 muss Satz 3 ausgefüllt werden!"
				error_set = 3

			if not error:
				# Berechne den Gewinner basierend auf den Satz-Ergebnissen
				# winner_score: Summe der gewonnenen Sätze
				# Team 1 gewinnt Satz = 1, Team 2 gewinnt Satz = 2
				# Also: winner_score = 2 bedeutet Team 1 hat beide Sätze gewonnen
				#       winner_score = 4 bedeutet Team 2 hat beide Sätze gewonnen
				#       winner_score = 3 bedeutet 1:1, dritter Satz entscheidet
				winner = -1

				if winner_score != 3:
					# Klarer Gewinner nach 2 Sätzen
					if winner_score == 2:
						winner = 0  # Team 1 (Index 0)
					elif winner_score == 4:
						winner = 1  # Team 2 (Index 1)
				else:
					# 1:1 nach 2 Sätzen, dritter Satz entscheidet
					winner_score += match_service.get_set_winner(
						sets[2][0], sets[2][1]
					)
					if winner_score == 4:  # 1 + 2 + 1 = 4
						winner = 0  # Team 1
					elif winner_score == 5:  # 2 + 1 + 2 = 5
						winner = 1  # Team 2

				if winner != -1:
					# Bereinige die Sätze: Ersetze None mit 0
					sets_clean = [
						[s if s is not None else 0 for s in pair]
						for pair in sets
					]

					# Sende das Ergebnis an BTP (winner + 1 weil BTP 1-basiert ist)
					match_service.send_result(
						CourtID, match, winner + 1, sets_clean
					)

					# Redirect zur Live-Matches Seite
					return redirect("matchflow:spiele")

	# Bereite Spielernamen für die Anzeige vor
	team1 = "-"
	team2 = "-"

	if match and match.get("players"):
		try:
			# Team 1 - Singles oder Doppel
			if len(match["players"][0]) == 1:
				team1 = f"{match['players'][0][0]['Firstname']} {
					match['players'][0][0]['Lastname']
				}"
			else:
				team1 = f"{match['players'][0][0]['Firstname']} {
					match['players'][0][0]['Lastname']
				} & {match['players'][0][1]['Firstname']} {
					match['players'][0][1]['Lastname']
				}"

			# Team 2 - Singles oder Doppel
			if len(match["players"][1]) == 1:
				team2 = f"{match['players'][1][0]['Firstname']} {
					match['players'][1][0]['Lastname']
				}"
			else:
				team2 = f"{match['players'][1][0]['Firstname']} {
					match['players'][1][0]['Lastname']
				} & {match['players'][1][1]['Firstname']} {
					match['players'][1][1]['Lastname']
				}"
		except (KeyError, IndexError, TypeError):
			team1 = "-"
			team2 = "-"

	# Zeige das Eingabeformular
	return render(
		request,
		"matchflow/ergebnis.html",
		{
			"feld": court["Name"] if court else CourtID,
			"team1": team1,
			"team2": team2,
			"error": error,
			"error_set": error_set,  # Welcher Satz hat den Fehler
			"court_id": CourtID,
			"form_data": form_data,  # Eingegebene Werte
		},
	)


def test(request):
	"""
	Test-Seite (wird aktuell nicht verwendet)
	"""
	return render(request, "matchflow/urkunden.html")


def meldungen_liste(request):
	"""
	Zeigt alle Meldungen (Events) als Buttons an (Events.Event[])
	"""
	msg = get_tournament_data()
	tournament_name = None
	if msg and "Result" in msg and "Tournament" in msg["Result"]:
		tournament_name = msg["Result"]["Tournament"].get("Name", "Tournament")
	from django.conf import settings

	from .utils.btp_wrapper import set_cache_handler_singleton

	# Fallback falls settings.TOURNAMENT_CACHE_DIR nicht gesetzt ist
	cache_dir = getattr(settings, "TOURNAMENT_CACHE_DIR", "cache/Tournament")

	cache_handler = CacheHandler(
		tournament_name,
		"disziplinen",
		ttl=99999999,
		cache_dir=cache_dir,
	)
	set_cache_handler_singleton(cache_handler)
	if not cache_handler.cache_file.exists():
		disziplinen = extract_and_cache_disziplinen(msg)
	else:
		disziplinen = cache_handler.get() or []
	# Debug-Ausgabe: Wie viele Meldungen wurden geladen?
	print(f"[DEBUG] Meldungen geladen: {len(disziplinen)}")
	disziplinen_view = [
		{"name": d.get("Name"), "id": d.get("ID")}
		for d in disziplinen
		if d.get("Name") and d.get("ID") is not None
	]
	from collections import defaultdict

	grouped = defaultdict(list)
	for d in disziplinen_view:
		prefix = d["name"][:2].upper()
		grouped[prefix].append(d)
	grouped_sorted = []
	for prefix in sorted(grouped.keys()):
		group = sorted(grouped[prefix], key=lambda x: x["name"].lower())
		grouped_sorted.append((prefix, group))
	# msg für Template-Debugging mitgeben
	return render(
		request,
		"matchflow/meldungen.html",
		{
			"meldungen_grouped": grouped_sorted,
			"_debug_msg": msg,
			"_debug_disziplinen": disziplinen,
		},
	)

# --- Import für btp_caller_service ---
import hashlib
import json
import logging
import os
import threading
import time

from asgiref.sync import async_to_sync
from btp_connector.utils import btp_utils
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from tournament_caller.tournament_caller import Caller

from . import match_service
from . import matches as matches_service
from .permissions import (
	ROLE_RESULT_INPUT,
	ROLE_SPIELE_VIEW,
	has_role,
	role_required,
)
from .services.certificate_service import CertificateGeneratorService
from .utils.btp_wrapper import (
	fetch_and_cache_tournament_data,
	get_tournament_data,
)
from .utils.cache_handler import CacheHandler

# Singleton für den Service-Thread
_caller_instance = None
_caller_running = False
_caller_thread = None
_caller_stop_event = threading.Event()


@csrf_exempt
def initialize_tournament(request):
	"""
	API-Endpoint zum Initialisieren von Turnierdaten vom BTP
	Wird vom Initialize-Button auf der Startseite aufgerufen

	Returns:
		JSON: {
			"success": bool,
			"message": str,
			"cache_valid": bool,
			"tournament_name": str (optional)
		}
	"""
	logger = logging.getLogger(__name__)

	try:
		# Hole aktuellen CacheHandler
		from .utils.btp_wrapper import _cache_handler_singleton

		handler = _cache_handler_singleton

		if not handler:
			logger.error("CacheHandler Singleton nicht initialisiert")
			return JsonResponse(
				{
					"success": False,
					"message": "Interner Fehler: CacheHandler nicht verfügbar",
					"cache_valid": False,
				}
			)

		# Versuche, Turnierdaten vom BTP zu laden
		logger.info("Starte Turnier-Initialisierung vom BTP...")
		msg = fetch_and_cache_tournament_data(handler)

		if msg and "Result" in msg:
			# Erfolgreicher BTP-Abruf, ggf. Ordner umbenennen
			new_name = handler.tournament_name
			if new_name not in ["Tournament", None]:
				logger.info(f"Turniername gefunden: {new_name}")

			tournament_display = new_name or "Tournament"
			return JsonResponse(
				{
					"success": True,
					"message": f"Turnierdaten erfolgreich geladen: {tournament_display}",
					"cache_valid": handler.is_valid(),
					"tournament_name": tournament_display,
				}
			)
		else:
			logger.warning("BTP-Abruf erfolgreich aber keine Daten erhalten")
			return JsonResponse(
				{
					"success": False,
					"message": "BTP-Server antwortet, aber keine Daten erhalten",
					"cache_valid": handler.is_valid(),
				}
			)

	except ConnectionError as e:
		logger.error(f"BTP Verbindungsfehler: {e}")
		return JsonResponse(
			{
				"success": False,
				"message": f"Verbindungsfehler zum BTP-Server: {str(e)}",
				"cache_valid": False,
			},
			status=503,
		)
	except Exception as e:
		logger.error(f"Fehler bei Turnier-Initialisierung: {e}", exc_info=True)
		return JsonResponse(
			{
				"success": False,
				"message": f"Fehler: {str(e)}",
				"cache_valid": False,
			},
			status=500,
		)


def meldung_detail(request, event_id):
	"""
	Zeigt alle Spieler, die für die Meldung (Event) mit event_id gemeldet sind.
	"""
	from .utils.btp_wrapper import get_tournament_data

	msg = get_tournament_data()
	players = []
	meldung_name = None
	# Stelle sicher, dass event_id als Integer verglichen wird
	try:
		event_id_int = int(event_id)
	except (ValueError, TypeError):
		event_id_int = event_id

	if msg and "Result" in msg and "Tournament" in msg["Result"]:
		tournament = msg["Result"]["Tournament"]
		events = tournament.get("Events", {})
		event_list = (
			events.get("Event", []) if isinstance(events, dict) else []
		)

		# Alle Events auflisten zum Debuggen
		all_event_ids = []
		for event in event_list:
			if isinstance(event, dict):
				all_event_ids.append(f"{event.get('ID')}={event.get('Name')}")

		# Finde Event mit dieser ID
		matching_event_ids = []
		for event in event_list:
			if isinstance(event, dict) and (
				event.get("ID") == event_id or event.get("ID") == event_id_int
			):
				meldung_name = event.get("Name")
				matching_event_ids = [event.get("ID")]
				break

		entries_raw = tournament.get("Entries", {}).get("Entry", [])
		entries = (
			entries_raw
			if isinstance(entries_raw, list)
			else [entries_raw]
			if entries_raw
			else []
		)
		player_ids = set()
		for entry in entries:
			if (
				isinstance(entry, dict)
				and entry.get("EventID") in matching_event_ids
			):
				# Sammle alle Spieler-IDs dynamisch
				for key in entry:
					if "Player" in key and "ID" in key:
						player_id = entry.get(key)
						if player_id:
							player_ids.add(player_id)
		all_players_raw = tournament.get("Players", {}).get("Player", [])
		all_players = (
			all_players_raw
			if isinstance(all_players_raw, list)
			else [all_players_raw]
			if all_players_raw
			else []
		)
		clubs_raw = tournament.get("Clubs", {}).get("Club", [])
		clubs = (
			clubs_raw
			if isinstance(clubs_raw, list)
			else [clubs_raw]
			if clubs_raw
			else []
		)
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
	# Debug-Output: Alle Spieler dieser Meldung ins Terminal
	print(f"\n{'=' * 60}")
	print(f"Meldung: {meldung_name}")
	print(f"Anzahl Spieler: {len(players)}")
	print(f"Player IDs gefunden: {player_ids}")
	print(f"Einträge total: {len(entries)}")
	for entry in entries[:3]:
		print(
			f"  Entry: EventID={entry.get('EventID')}, P1={entry.get('Player1ID')}, P2={entry.get('Player2ID')}"
		)
	print(f"{'=' * 60}")
	for i, player in enumerate(players, 1):
		print(f"{i:3}. {player['name']:<30} | {player['club']}")
	print(f"{'=' * 60}\n")

	# Debug-Output
	print(f"\n{'=' * 60}")
	print(f"Meldung: {meldung_name}")
	print(f"Event-ID: {matching_event_ids}")
	print(f"Anzahl Spieler im Output: {len(players)}")
	if "player_ids" in locals():
		print(
			f"Unique Player-IDs gefunden: {len(player_ids)} -> {sorted(player_ids)}"
		)
		print(
			f"Spieler in id_to_player vorhanden: {sum(1 for pid in player_ids if pid in id_to_player)}"
		)
		matching_entries = [
			e
			for e in entries
			if isinstance(e, dict) and e.get("EventID") in matching_event_ids
		]
		print(f"Entries für diese Event-ID: {len(matching_entries)}")
		if matching_entries:
			print(f"  Erste Entry: {matching_entries[0]}")
	print(f"{'=' * 60}\n")

	return render(
		request,
		"matchflow/meldung_detail.html",
		{"players": players, "meldung_name": meldung_name},
	)


# --- NFC Scanner Endpoint ---
@csrf_exempt
@login_required
@role_required(ROLE_RESULT_INPUT)
def nfc_scan(request):
	"""
	API Endpoint für NFC-Scanner
	Empfängt gescannte NFC-Tag-Daten und broadcastet sie via WebSocket

	POST /nfc/scan/
	Content-Type: application/json
	{
		"uid": "ABC123...",
		"url": "/ergebnis/1"
	}

	Returns:
		JSON: {"status": "ok"} wenn erfolgreich
	"""
	if request.method == "POST":
		try:
			# Parse JSON body
			data = json.loads(request.body)
			uid = data.get("uid")
			url = data.get("url")

			if not uid or not url:
				return JsonResponse(
					{"error": "Missing uid or url"}, status=400
				)

			# Broadcast via WebSocket Channel Layer
			channel_layer = get_channel_layer()
			async_to_sync(channel_layer.group_send)(
				"nfc_scans",
				{
					"type": "nfc.message.receive",
					"message": {
						"uid": uid,
						"url": url,
						"timestamp": time.time(),
					},
				},
			)

			logging.info(f"✅ NFC Scan gescannt: {uid} -> {url}")
			return JsonResponse({"status": "ok"})

		except json.JSONDecodeError:
			return JsonResponse({"error": "Invalid JSON"}, status=400)
		except Exception as e:
			logging.error(f"❌ NFC Endpoint Error: {e}")
			return JsonResponse({"error": str(e)}, status=500)

	return JsonResponse({"error": "Method not allowed"}, status=405)


@login_required
@role_required(ROLE_RESULT_INPUT)
def ergebnis_eintragen(request):
	"""
	Generische Ergebnis-Eingabe Seite ohne festes Feld

	Funktionsweise:
	1. Zeigt leere Seite mit "Warte auf NFC-Tag" Nachricht
	2. WebSocket verbindet sich zu ws/nfc-scans/
	3. NFC-Tag wird gescannt -> Browser empfängt die URL
	4. JavaScript navigiert zur tatsächlichen ergebnis/<CourtID>/ Seite

	GET /ergebnis_eintragen/ → Zeigt Warte-Seite
	"""
	return render(request, "matchflow/ergebnis_eintragen.html")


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
	ampelfarbe = "red"
	live_matches = []

	# Hole Daten mit Cache
	msg = get_tournament_data()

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
		msg = get_tournament_data()
		logger = logging.getLogger("tournament_automation")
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
	Dashboard-Startseite (Tournament Control Center)
	Zeigt Status und kompakte Vorschauen für zentrale Bereiche

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte index.html Template
	"""
	from .utils.btp_wrapper import _cache_handler_singleton

	if request.user.is_authenticated and not request.user.is_superuser:
		has_result_role = has_role(request.user, ROLE_RESULT_INPUT)
		has_spiele_role = has_role(request.user, ROLE_SPIELE_VIEW)

		if has_result_role and not has_spiele_role:
			return redirect("matchflow:ergebnis_eintragen")
		if has_spiele_role and not has_result_role:
			return redirect("matchflow:felder")

	# Zeige Caller-Status
	caller_status = "Inaktiv"
	ampelfarbe = "red"
	if _caller_running:
		caller_status = "Gestartet (läuft)"
		ampelfarbe = "green"

	# Prüfe Cache-Status
	cache_handler = _cache_handler_singleton
	cache_valid = False
	if cache_handler:
		cache_valid = cache_handler.is_valid()

	try:
		msg = get_tournament_data() or {}
	except Exception as e:
		logging.error(
			"Fehler beim Laden der Turnierdaten fürs Dashboard: %s", e
		)
		msg = {}

	live_preview = []
	upcoming_preview = []
	free_courts_preview = []
	meldungen_preview = []
	matches_on_court_count = 0
	free_courts_count = 0
	total_courts_count = 0
	occupied_courts_count = 0
	court_utilization_pct = 0
	upcoming_total_count = 0
	meldungen_total_count = 0
	avg_match_duration_text = "-"
	operations_state = "Ruhig"

	def _format_match_team(team_data):
		if not team_data:
			return "-"
		if len(team_data) == 1:
			player = team_data[0]
			return f"{player.get('Firstname', '')} {player.get('Lastname', '')}".strip()
		first = team_data[0]
		second = team_data[1]
		first_name = (
			f"{first.get('Firstname', '')} {first.get('Lastname', '')}".strip()
		)
		second_name = f"{second.get('Firstname', '')} {second.get('Lastname', '')}".strip()
		return f"{first_name} & {second_name}".strip()

	def _format_hh_mm(value):
		if not value:
			return "-"
		time_str = str(value)
		try:
			if "T" in time_str:
				time_part = time_str.split("T", maxsplit=1)[1]
			elif " " in time_str:
				time_part = time_str.split(" ", maxsplit=1)[1]
			else:
				time_part = time_str
			return ":".join(time_part.split(":")[:2])
		except Exception:
			return "-"

	def _to_float(value):
		try:
			return float(value)
		except (TypeError, ValueError):
			return None

	if msg:
		try:
			spiele_payload = _build_spiele_payload(msg)
			all_live = spiele_payload.get("spiele", [])
			live_preview = all_live[:3]
			matches_on_court_count = len(all_live)

			tournament = msg.get("Result", {}).get("Tournament", {})
			courts_raw = tournament.get("Courts", {}).get("Court", [])
			courts = (
				courts_raw
				if isinstance(courts_raw, list)
				else [courts_raw]
				if courts_raw
				else []
			)

			for court in courts:
				if not court.get("MatchID"):
					free_courts_preview.append(
						{
							"name": court.get("Name", "-"),
							"location": court.get("Location", ""),
						}
					)

			total_courts_count = len(courts)
			occupied_courts_count = matches_on_court_count
			free_courts_count = len(free_courts_preview)
			if total_courts_count > 0:
				court_utilization_pct = int(
					round((occupied_courts_count / total_courts_count) * 100)
				)
			free_courts_preview = free_courts_preview[:3]

			upcoming_all = matches_service.get_upcoming_matches(msg, limit=30)
			upcoming_total_count = len(upcoming_all)
			for match in upcoming_all[:3]:
				players = match.get("players", [[], []])
				team1 = _format_match_team(
					players[0] if len(players) > 0 else []
				)
				team2 = _format_match_team(
					players[1] if len(players) > 1 else []
				)
				upcoming_preview.append(
					{
						"CourtID": match.get("CourtID", "-"),
						"team1_display": team1,
						"team2_display": team2,
						"display_time": _format_hh_mm(
							match.get("PlannedTime")
						),
					}
				)

			entries_raw = tournament.get("Entries", {}).get("Entry", [])
			entries_list = (
				entries_raw
				if isinstance(entries_raw, list)
				else [entries_raw]
				if entries_raw
				else []
			)
			meldungen_total_count = len(entries_list)

			all_matches_raw = tournament.get("Matches", {}).get("Match", [])
			all_matches_list = (
				all_matches_raw
				if isinstance(all_matches_raw, list)
				else [all_matches_raw]
				if all_matches_raw
				else []
			)
			duration_values = []
			for match in all_matches_list:
				winner = match.get("Winner")
				if winner not in (1, 2):
					continue
				duration = _to_float(match.get("Duration"))
				if duration and duration > 0:
					duration_values.append(duration)

			if duration_values:
				avg_duration = sum(duration_values) / len(duration_values)
				if avg_duration > 300:
					avg_duration_minutes = int(round(avg_duration / 60))
				else:
					avg_duration_minutes = int(round(avg_duration))
				avg_match_duration_text = f"{avg_duration_minutes} min"

			events = tournament.get("Events", {})
			event_list = (
				events.get("Event", []) if isinstance(events, dict) else []
			)
			for event in event_list[:3]:
				if isinstance(event, dict):
					meldungen_preview.append(
						{
							"id": event.get("ID"),
							"name": event.get("Name", "-"),
						}
					)
		except Exception as e:
			logging.error("Fehler beim Laden des Dashboard-Kontexts: %s", e)

	if court_utilization_pct >= 75:
		operations_state = "Hohe Auslastung"
	elif court_utilization_pct >= 40:
		operations_state = "Stabil"

	# Lade GameRules für Dashboard
	from .models import GameRules

	game_rules_options = list(
		GameRules.objects.all().order_by("min_points_to_win", "name")
	)
	actual_active_rule = GameRules.objects.filter(is_active=True).first()

	return render(
		request,
		"matchflow/index.html",
		{
			"caller_status": caller_status,
			"ampelfarbe": ampelfarbe,
			"cache_valid": cache_valid,
			"live_preview": live_preview,
			"upcoming_preview": upcoming_preview,
			"free_courts_preview": free_courts_preview,
			"meldungen_preview": meldungen_preview,
			"matches_on_court_count": matches_on_court_count,
			"free_courts_count": free_courts_count,
			"total_courts_count": total_courts_count,
			"occupied_courts_count": occupied_courts_count,
			"court_utilization_pct": court_utilization_pct,
			"upcoming_total_count": upcoming_total_count,
			"meldungen_total_count": meldungen_total_count,
			"avg_match_duration_text": avg_match_duration_text,
			"operations_state": operations_state,
			"game_rules_options": game_rules_options,
			"active_game_rule": actual_active_rule,
		},
	)


@login_required
def api_switch_game_rule(request, rule_id):
	"""
	API-Endpoint: Wechselt die aktive Spielregel
	Nur für Superuser erreichbar

	POST /api/game-rules/switch/<rule_id>/
	Response: JSON mit Status
	"""
	if not request.user.is_superuser:
		return JsonResponse({"error": "Unauthorized"}, status=403)

	if request.method != "POST":
		return JsonResponse({"error": "Method not allowed"}, status=405)

	from .models import GameRules

	try:
		selected_rule = GameRules.objects.get(id=rule_id)
		# Deaktiviere alle anderen Regeln
		GameRules.objects.exclude(id=rule_id).update(is_active=False)
		# Aktiviere die ausgewählte Regel
		selected_rule.is_active = True
		selected_rule.save()

		return JsonResponse(
			{
				"success": True,
				"message": f"Spielregeln geändert: {selected_rule.name}",
				"active_rule": {
					"id": selected_rule.id,  # ty:ignore[unresolved-attribute]
					"name": selected_rule.name,
					"min_points": selected_rule.min_points_to_win,
					"max_points": selected_rule.max_points_deuce,
				},
			}
		)
	except GameRules.DoesNotExist:
		return JsonResponse(
			{"error": "Regelkonfiguration nicht gefunden"}, status=404
		)
	except Exception as e:
		return JsonResponse({"error": str(e)}, status=500)


@login_required
@role_required(ROLE_SPIELE_VIEW)
def naechste_spiele(request):
	"""
	Nächste Spiele Anzeige
	Zeigt die nächsten 5 anstehenden Matches

	Args:
		request: Django HTTP-Request

	Returns:
		Gerenderte naechste_spiele.html Template
	"""
	msg = get_tournament_data()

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
		upcoming = matches_service.get_upcoming_matches(msg, limit=6)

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

			# Extrahiere Startzeit
			planned_time = match.get("PlannedTime")
			if planned_time:
				time_str = str(planned_time)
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
		spiele_weitere = spiele[3:6]
		last_btp_query_time = match_service.get_last_btp_query_time().strftime(
			"%H:%M:%S"
		)
		return render(
			request,
			"matchflow/naechste_spiele.html",
			{
				"spiele_nächste": spiele_nächste,
				"spiele_weitere": spiele_weitere,
				"error": None,
				"last_btp_query_time": last_btp_query_time,
			},
		)

	except Exception as e:
		return render(
			request,
			"matchflow/naechste_spiele.html",
			{"spiele": [], "error": str(e)},
		)


@login_required
@role_required(ROLE_SPIELE_VIEW)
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
	msg = get_tournament_data()
	payload = _build_spiele_payload(msg)
	payload["last_btp_query_time"] = match_service.get_last_btp_query_time()
	return render(request, "matchflow/felder.html", payload)


@login_required
@role_required(ROLE_SPIELE_VIEW)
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
	msg = get_tournament_data()
	payload = _build_spiele_payload(msg)
	payload["last_btp_query_time"] = match_service.get_last_btp_query_time()
	payload["can_enter_results"] = request.user.is_superuser or has_role(
		request.user, ROLE_RESULT_INPUT
	)
	return render(request, "matchflow/live_matches.html", payload)


@login_required
@role_required(ROLE_SPIELE_VIEW)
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
	msg = get_tournament_data()
	payload = _build_spiele_payload(msg)
	payload["can_enter_results"] = request.user.is_superuser or has_role(
		request.user, ROLE_RESULT_INPUT
	)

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
	last_query_time = match_service.get_last_btp_query_time()
	if last_query_time:
		response["X-Last-BTP-Query"] = last_query_time.isoformat()

	return response

	return JsonResponse(matches_service.get_live_matches_payload())


@login_required
@role_required(ROLE_RESULT_INPUT)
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

					# Redirect zurück zur NFC-Warte-Seite (für nächsten Tag)
					return redirect("matchflow:ergebnis_eintragen")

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
	cache_dir = getattr(settings, "TOURNAMENT_CACHE_DIR", None)
	if cache_dir is None:
		import os
		from pathlib import Path

		base_dir = getattr(
			settings,
			"BASE_DIR",
			Path(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
		)
		cache_dir = base_dir / "cache"
	# Fallback für None-Turniername
	if not tournament_name:
		tournament_name = "Tournament"
	cache_handler = CacheHandler(
		tournament_name,
		"disziplinen",
		ttl=99999999,
		cache_dir=cache_dir,
	)
	set_cache_handler_singleton(cache_handler)
	# Extrahiere Disziplinen IMMER aus den aktuellen Turnierdaten (msg)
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
			"debug_msg": msg,
			"debug_disziplinen": disziplinen,
		},
	)


@login_required
def api_spieler_suche(request):
	"""
	Autocomplete-Endpoint: Gibt Spieler zurück die dem Suchbegriff entsprechen.
	Nur Spieler die tatsächlich im Turnier angemeldet sind.

	GET-Parameter:
	    q  — Teilstring (mind. 2 Zeichen) des Spielernamens

	Response (JSON):
	    {"players": [{"id": 42, "name": "Max Mueller", "member_id": "..."}, ...]}
	"""
	query = request.GET.get("q", "").strip()
	if len(query) < 2:
		return JsonResponse({"players": []})

	msg = get_tournament_data()
	if not msg:
		return JsonResponse({"players": []})

	tournament = msg.get("Result", {}).get("Tournament", {})
	raw_players = tournament.get("Players", {}).get("Player", [])
	if not isinstance(raw_players, list):
		raw_players = [raw_players] if raw_players else []

	query_lower = query.lower()
	matched = []
	for p in raw_players:
		fn = (p.get("Firstname", "") or "").lower()
		ln = (p.get("Lastname", "") or "").lower()
		fullname = f"{fn} {ln}"
		if query_lower in fn or query_lower in ln or query_lower in fullname:
			matched.append(
				{
					"id": p.get("ID"),
					"name": f"{p.get('Firstname', '')} {p.get('Lastname', '')}".strip(),
					"member_id": p.get("MemberID", "") or "",
				}
			)
		if len(matched) >= 10:
			break

	matched.sort(key=lambda x: x["name"])
	return JsonResponse({"players": matched})


@login_required
def api_spieler_ausstehend(request):
	"""
	API-Endpoint: Gibt alle noch ausstehenden Matches für einen Spieler zurück.

	GET-Parameter:
	    q  — Suchbegriff: Spieler-ID (int), Name (Teilstring) oder MemberID

	Beispiele:
	    /api/spieler/ausstehend/?q=42
	    /api/spieler/ausstehend/?q=Mueller
	    /api/spieler/ausstehend/?q=Max+Mueller

	Response (JSON):
	    {
	        "query": "<eingabe>",
	        "players_found": [{"id": 42, "name": "Max Mueller"}, ...],
	        "remaining":  [<match>, ...],   // noch zu spielen
	        "on_court":   [<match>, ...],   // gerade auf dem Feld
	        "finished":   [<match>, ...],   // bereits abgeschlossen
	        "counts": {"remaining": n, "on_court": n, "finished": n}
	    }

	Jeder Match-Eintrag enthält:
	    match_id, discipline, team1, team2, planned_time, court (falls bekannt)
	"""
	logger = logging.getLogger(__name__)
	query = request.GET.get("q", "").strip()
	if not query:
		return JsonResponse(
			{"error": "Bitte Suchbegriff (q=) angeben."}, status=400
		)

	msg = get_tournament_data()
	if not msg:
		return JsonResponse(
			{"error": "Keine Turnierdaten verfügbar."}, status=503
		)

	result = matches_service.find_remaining_matches_for_player(msg, query)

	def _fmt_team(team: list) -> str:
		names = [
			f"{p.get('Firstname', '')} {p.get('Lastname', '')}".strip()
			for p in team
		]
		return " & ".join(names)

	def _fmt_match(m: dict) -> dict:
		teams = m.get("players", [[], []])
		return {
			"match_id": m.get("MatchID") or m.get("ID"),
			"discipline": matches_service.normalize_discipline_name(
				m.get("discipline_name", "")
			),
			"team1": _fmt_team(teams[0]) if len(teams) > 0 else "-",
			"team2": _fmt_team(teams[1]) if len(teams) > 1 else "-",
			"planned_time": str(m.get("PlannedTime") or ""),
			"court": m.get("CourtID") or "",
		}

	players_out = [
		{
			"id": p.get("ID"),
			"name": f"{p.get('Firstname', '')} {p.get('Lastname', '')}".strip(),
			"member_id": p.get("MemberID", ""),
		}
		for p in result["players_found"]
	]

	return JsonResponse(
		{
			"query": query,
			"players_found": players_out,
			"remaining": [_fmt_match(m) for m in result["remaining"]],
			"on_court": [_fmt_match(m) for m in result["on_court"]],
			"finished": [_fmt_match(m) for m in result["finished"]],
			"counts": {
				"remaining": len(result["remaining"]),
				"on_court": len(result["on_court"]),
				"finished": len(result["finished"]),
			},
		}
	)


# --- Certificate (Urkunden) Views - Admin Only ---


@login_required
@login_required
def admin_certificates_list(request):
	"""
	Admin-View: Zeigt alle Disziplinen als Buttons an.
	Klick auf einen Button generiert die Urkunden-PDF für diese Disziplin.
	"""
	if not request.user.is_superuser:
		return redirect("matchflow:index")

	msg = get_tournament_data()
	disziplinen = []

	# Extrahiere Disziplinen direkt aus den Turnierdaten (wie in meldungen_liste)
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

	# Gruppiere Disziplinen nach Prefix (JE, MD, etc.)
	from collections import defaultdict

	disziplinen_view = [
		{"Name": d.get("Name"), "ID": d.get("ID")}
		for d in disziplinen
		if d.get("Name") and d.get("ID") is not None
	]

	grouped = defaultdict(list)
	for d in disziplinen_view:
		prefix = d["Name"][:2].upper()
		grouped[prefix].append(d)

	grouped_sorted = []
	for prefix in sorted(grouped.keys()):
		group = sorted(grouped[prefix], key=lambda x: x["Name"].lower())
		grouped_sorted.append((prefix, group))

	return render(
		request,
		"matchflow/admin/certificates.html",
		{"disziplinen_grouped": grouped_sorted},
	)


@login_required
@login_required
def api_generate_certificate(request, discipline_id):
	"""
	API-Endpoint: Generiert eine Urkunden-PDF und gibt sie zurück.
	Admin-only.

	GET /api/urkunden/generate/<discipline_id>/
	Response: PDF als Dateidownload
	"""
	if not request.user.is_superuser:
		return JsonResponse({"error": "Unauthorized"}, status=403)

	import io
	import os
	from pathlib import Path

	from weasyprint import CSS
	from weasyprint import HTML as WeasyHTML

	try:
		msg = get_tournament_data()
		if not msg:
			return JsonResponse(
				{"error": "Keine Turnierdaten verfügbar"}, status=503
			)

		# Import tournament_certificates modules mit korrektem Working Directory
		import tournament_certificates as tc_module
		from btp_connector.utils import btp_utils
		from jinja2 import Environment, FileSystemLoader
		from tournament_certificates.settings import get_settings
		from tournament_certificates.utils import (
			get_full_discipline_name,
			get_winner,
		)

		# Finde das tournament_certificates root Verzeichnis
		# tc_module.__file__ = ".../tournament_certificates/src/tournament_certificates/__init__.py"
		# Also parent.parent.parent um zu ".../tournament_certificates/" zu kommen
		tc_path = Path(tc_module.__file__).parent.parent.parent
		original_cwd = os.getcwd()

		try:
			os.chdir(tc_path)

			# Finde Disziplin
			tournament = msg.get("Result", {}).get("Tournament", {})
			events = tournament.get("Events", {})
			event_list = (
				events.get("Event", []) if isinstance(events, dict) else []
			)

			discipline = next(
				(e for e in event_list if e.get("ID") == discipline_id),
				None,
			)

			if not discipline:
				return JsonResponse(
					{"error": f"Disziplin {discipline_id} nicht gefunden"},
					status=400,
				)

			# Hole Draw
			draws = btp_utils.get_draws(tournament)
			draw = next(
				(d for d in draws if d.get("EventID") == discipline_id),
				None,
			)

			if not draw:
				return JsonResponse(
					{"error": "Draw für Disziplin nicht gefunden"},
					status=400,
				)

			# Berechne Winner
			winner = get_winner(msg, draw)
			if not winner:
				return JsonResponse(
					{"error": "Keine Gewinner gefunden"},
					status=400,
				)

			# Lade Settings
			import json

			settings_file = tc_path / "config" / "settings.json"
			with open(settings_file) as f:
				settings = json.load(f)

			# Erstelle PDF (wie in tournament_certificates)
			import pathlib

			template_dir = Path("templates")
			env = Environment(loader=FileSystemLoader(str(template_dir)))

			main_template = env.get_template("html/main.html")
			css_template = env.get_template("style/style.css")
			css = CSS(string=css_template.render())

			# Render Pages und setze winner_style je nach Single/Double
			winner_style = None
			pages_html = ""
			for place in ["1", "2", "3"]:
				if place in winner:
					page_template = env.get_template("html/page.html")
					winner_template = env.get_template("html/winner.html")

					players = winner[place]
					# Setze den richtigen Style basierend auf Spieleranzahl
					if len(players) < 2:
						style = env.get_template("style/style_single.css")
						winner_style = CSS(string=style.render())
					else:
						style = env.get_template("style/style_double.css")
						winner_style = CSS(string=style.render())

					winner_html = winner_template.render(winners=players)

					bg_path = (
						pathlib.Path(settings["bg_img"]).absolute().as_uri()
					)
					sign_left_img = (
						pathlib.Path(settings["sign_left_img"])
						.absolute()
						.as_uri()
					)
					sign_right_img = (
						pathlib.Path(settings["sign_right_img"])
						.absolute()
						.as_uri()
					)

					page_html = page_template.render(
						place=int(place),
						winner=winner_html,
						discipline=get_full_discipline_name(
							discipline["Name"]
						),
						settings=settings,
						bg_img=bg_path,
						sign_left_img=sign_left_img,
						sign_right_img=sign_right_img,
					)

					if pages_html:
						pages_html += "\n<div class='page-break'></div>\n"
					pages_html += page_html

			html_str = main_template.render(pages=pages_html)
			html_obj = WeasyHTML(string=html_str)
			pdf_bytes = io.BytesIO()

			# Schreibe PDF mit beiden Stylesheets wie im Original
			html_obj.write_pdf(
				pdf_bytes,
				stylesheets=[css, winner_style] if winner_style else [css],
			)
			pdf_bytes.seek(0)

			filename = f"{discipline['Name'].replace(' ', '_')}.pdf"
			response = HttpResponse(
				pdf_bytes.getvalue(), content_type="application/pdf"
			)
			response["Content-Disposition"] = f'inline; filename="{filename}"'

			return response

		finally:
			# Wechsle zurück
			os.chdir(original_cwd)

	except ValueError as e:
		logger = logging.getLogger(__name__)
		logger.error(f"Validierungsfehler: {e}")
		return JsonResponse({"error": str(e)}, status=400)
	except Exception as e:
		logger = logging.getLogger(__name__)
		logger.error(f"Fehler beim Generieren der Urkunde: {e}", exc_info=True)
		return JsonResponse({"error": str(e)}, status=500)


@login_required
def admin_certificate_settings(request):
	"""
	Admin-View: Bearbeitet die Settings für Urkunden-Generierung
	(Hintergrund, Unterschriften, Datum, Stadt, etc.)
	"""
	if not request.user.is_superuser:
		return redirect("matchflow:index")

	settings_dict = {}

	try:
		cert_service = CertificateGeneratorService()
		settings_dict = cert_service.get_settings()
	except Exception as e:
		logger = logging.getLogger(__name__)
		logger.error(f"Fehler beim Laden der Settings: {e}")

	if request.method == "POST":
		try:
			# Update Settings
			new_settings = {
				"city": request.POST.get("city", ""),
				"date": request.POST.get("date", ""),
				"sign_left": request.POST.get("sign_left", ""),
				"sign_right": request.POST.get("sign_right", ""),
				# Bilder-Pfade nur wenn neue Dateien hochgeladen
				"bg_img": request.POST.get(
					"bg_img", settings_dict.get("bg_img", "")
				),
				"sign_left_img": request.POST.get(
					"sign_left_img", settings_dict.get("sign_left_img", "")
				),
				"sign_right_img": request.POST.get(
					"sign_right_img", settings_dict.get("sign_right_img", "")
				),
			}

			cert_service = CertificateGeneratorService()
			cert_service.update_settings(new_settings)

			# Reload Settings nach Update
			settings_dict = cert_service.get_settings()

			return render(
				request,
				"matchflow/admin/certificate_settings.html",
				{
					"settings": settings_dict,
					"message": "Einstellungen gespeichert!",
				},
			)

		except Exception as e:
			logger = logging.getLogger(__name__)
			logger.error(f"Fehler beim Speichern der Settings: {e}")
			return render(
				request,
				"matchflow/admin/certificate_settings.html",
				{"settings": settings_dict, "error": str(e)},
			)

	return render(
		request,
		"matchflow/admin/certificate_settings.html",
		{"settings": settings_dict},
	)


@login_required
def admin_manual_certificate(request):
	"""
	Admin-View: Manuelle Urkunden-Generierung
	Erlaubt es, Platzierungen und Spieler manuell auszuwählen
	und eine eigene Urkunde zu erstellen.
	"""
	if not request.user.is_superuser:
		return redirect("matchflow:index")

	msg = get_tournament_data()
	players_list = []
	disciplines = []

	if msg and "Result" in msg and "Tournament" in msg["Result"]:
		tournament = msg["Result"]["Tournament"]

		# Hole alle Spieler
		players_raw = tournament.get("Players", {}).get("Player", [])
		players_list = (
			players_raw if isinstance(players_raw, list) else [players_raw]
		)

		# Hole alle Disziplinen
		try:
			cert_service = CertificateGeneratorService()
			disciplines = cert_service.get_disciplines(msg)
		except Exception:
			disciplines = []

	if request.method == "POST":
		try:
			# Parse die Eingabe
			is_double = request.POST.get("is_double") == "on"
			discipline_name = request.POST.get("discipline", "")
			place = int(request.POST.get("place", 1))

			# Sammle die Spieler-IDs
			player_ids = []
			if is_double:
				p1_id = request.POST.get("player1_id")
				p2_id = request.POST.get("player2_id")
				if p1_id and p2_id:
					player_ids = [int(p1_id), int(p2_id)]
			else:
				p1_id = request.POST.get("player1_id")
				if p1_id:
					player_ids = [int(p1_id)]

			if not player_ids:
				raise ValueError("Keine Spieler ausgewählt")

			# Hole Player-Objekte
			players_selected = [
				p for p in players_list if p.get("ID") in player_ids
			]

			if len(players_selected) != len(player_ids):
				raise ValueError("Ein oder mehrere Spieler nicht gefunden")

			# Erstelle Winner-Dict im Format das certificate service erwartet
			winners = {str(place): players_selected}

			# Generiere PDF
			cert_service = CertificateGeneratorService()
			pdf_bytes = cert_service._create_certificate_pdf(
				winners, discipline_name
			)

			# Gib PDF zurück
			response = HttpResponse(pdf_bytes, content_type="application/pdf")
			filename = f"{discipline_name.replace(' ', '_')}_{place}.pdf"
			response["Content-Disposition"] = f'inline; filename="{filename}"'

			return response

		except Exception as e:
			logger = logging.getLogger(__name__)
			logger.error(f"Fehler bei manueller Urkundenerstellung: {e}")

			return render(
				request,
				"matchflow/admin/manual_certificate.html",
				{
					"players": players_list,
					"disciplines": disciplines,
					"error": str(e),
				},
			)

	return render(
		request,
		"matchflow/admin/manual_certificate.html",
		{"players": players_list, "disciplines": disciplines},
	)


def update_time(request):
	# Füge Zeitstempel der letzten BTP-Abfrage als Header hinzu
	response = {}
	last_query_time = match_service.get_last_btp_query_time()
	print(last_query_time)
	if last_query_time:
		response["last_btp_query_time"] = last_query_time.isoformat()

	return response

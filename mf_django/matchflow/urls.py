"""
URL Configuration für MatchFlow App
Definiert alle verfügbaren URLs und ihre zugehörigen Views
"""

from django.urls import path

from . import views

urlpatterns = [
	# Initialisierungs-Endpoint
	path("api/initialize/", views.initialize_tournament, name="initialize"),
	# NFC Scanner Endpoint
	path("nfc/scan/", views.nfc_scan, name="nfc_scan"),
	# Generische Ergebnis-Eingabe (wartet auf NFC-Tag)
	path(
		"ergebnis_eintragen/",
		views.ergebnis_eintragen,
		name="ergebnis_eintragen",
	),
	# Hauptseite mit Navigation
	path("", views.index, name="home"),
	# Felder-Übersicht
	path("felder/", views.spiele_uebersicht, name="felder"),
	# Urkunden-Management (Admin only)
	path(
		"urkunden/",
		views.admin_certificates_list,
		name="admin_certificates_list",
	),
	path(
		"urkunden/settings/",
		views.admin_certificate_settings,
		name="admin_certificate_settings",
	),
	path(
		"urkunden/manual/",
		views.admin_manual_certificate,
		name="admin_manual_certificate",
	),
	path(
		"api/urkunden/generate/<int:discipline_id>/",
		views.api_generate_certificate,
		name="api_generate_certificate",
	),
	# Live-Matches Anzeige (neue HTMX-basierte Version)
	path("spiele/", views.live_matches, name="spiele"),
	# Nächste Spiele Anzeige
	path("naechste/", views.naechste_spiele, name="naechste_spiele"),
	# HTMX Endpoint für dynamische Match-List Updates
	path("spiele/list/", views.spiele_list, name="spiele_list"),
	path(
		"spiele/update-time",
		views.update_time,
		name="update_time",
	),
	# Caller-Seite
	path("caller/", views.caller, name="caller"),
	path("caller/tts-test/", views.tts_test, name="tts_test"),
	# API-Endpoint für Live-Matches (JSON, für WebSocket-Fallback)
	# path("spiele/api/", views.live_matches, name="spiele_api"),
	# Ergebnis-Eingabe für ein bestimmtes Feld
	path("ergebnis/<str:CourtID>/", views.ergebnis_eingabe, name="ergebnis"),
	# Meldungen-Liste
	path("meldungen/", views.meldungen_liste, name="meldungen_liste"),
	path(
		"meldungen/<int:event_id>/",
		views.meldung_detail,
		name="meldung_detail",
	),
	# API: Spieler-Autocomplete (nur Turnierspieler)
	path(
		"api/spieler/suche/",
		views.api_spieler_suche,
		name="api_spieler_suche",
	),
	# API: Ausstehende Matches für einen Spieler
	path(
		"api/spieler/ausstehend/",
		views.api_spieler_ausstehend,
		name="api_spieler_ausstehend",
	),
	# API: Spielregeln wechseln (Admin only)
	path(
		"api/game-rules/switch/<int:rule_id>/",
		views.api_switch_game_rule,
		name="api_switch_game_rule",
	),
]

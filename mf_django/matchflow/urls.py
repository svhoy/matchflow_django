"""
URL Configuration für MatchFlow App
Definiert alle verfügbaren URLs und ihre zugehörigen Views
"""

from django.urls import path

from . import views

urlpatterns = [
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
	# Urkunden-Seite
	path("urkunden/", views.urkunden, name="urkunden"),
	# Felder-Übersicht
	path("felder/", views.spiele_uebersicht, name="felder"),
	# Live-Matches Anzeige (neue HTMX-basierte Version)
	path("spiele/", views.live_matches, name="spiele"),
	# Nächste Spiele Anzeige
	path("naechste/", views.naechste_spiele, name="naechste_spiele"),
	# HTMX Endpoint für dynamische Match-List Updates
	path("spiele/list/", views.spiele_list, name="spiele_list"),
	# Caller-Seite
	path("caller/", views.caller, name="caller"),
	path("caller/tts-test/", views.tts_test, name="tts_test"),
	# API-Endpoint für Live-Matches (JSON, für WebSocket-Fallback)
	# path("spiele/api/", views.live_matches, name="spiele_api"),
	# Ergebnis-Eingabe für ein bestimmtes Feld
	path("ergebnis/<str:CourtID>/", views.ergebnis_eingabe, name="ergebnis"),
	# Test-Seite
	path("test/", views.urkunden, name="test"),
	# Meldungen-Liste
	path("meldungen/", views.meldungen_liste, name="meldungen_liste"),
	path(
		"meldungen/<int:event_id>/",
		views.meldung_detail,
		name="meldung_detail",
	),
]

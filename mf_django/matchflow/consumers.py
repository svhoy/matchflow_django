"""
WebSocket Consumer für Live-Match Updates
Implementiert Server-Side Push mit Django Channels
"""

import asyncio
import json
import logging
from contextlib import suppress
from datetime import datetime

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer

from . import matches as matches_service

# Logger für WebSocket-Aktivitäten
logger = logging.getLogger(__name__)


class DateTimeEncoder(json.JSONEncoder):
	"""
	Custom JSON Encoder für datetime Objekte
	Konvertiert datetime zu ISO-Format String (z.B. "2026-02-02T19:00:00")
	"""

	def default(self, obj):
		if isinstance(obj, datetime):
			return obj.isoformat()
		return super().default(obj)


class LiveMatchesConsumer(AsyncWebsocketConsumer):
	"""
	WebSocket Consumer für Live-Matches

	Funktionsweise:
	1. Client verbindet sich
	2. Server pollt alle 30 Sekunden das BTP-System
	3. Bei Änderungen wird ein Update per WebSocket gesendet
	4. Client disconnected -> Polling wird beendet
	"""

	async def connect(self):
		"""
		Wird aufgerufen wenn ein Client sich verbindet
		Akzeptiert die Verbindung und startet den Update-Loop
		"""
		logger.info("WebSocket connected, starting update loop")

		# Akzeptiere die WebSocket-Verbindung
		await self.accept()

		# Starte den Background-Task für Updates
		self._sender_task = asyncio.create_task(self._send_updates())

	async def disconnect(self, close_code):
		"""
		Wird aufgerufen wenn ein Client disconnected
		Stoppt den Update-Loop sauber

		Args:
			close_code: WebSocket close code
		"""
		if hasattr(self, "_sender_task"):
			# Cancele den Background-Task
			self._sender_task.cancel()

			# Warte auf das Ende (und ignoriere CancelledError)
			with suppress(asyncio.CancelledError):
				await self._sender_task

	async def _send_updates(self):
		"""
		Background-Task der alle 30 Sekunden Match-Daten holt
		Sendet nur Updates wenn sich Daten geändert haben

		Läuft endlos bis der Client disconnected oder ein Fehler auftritt
		"""
		last_payload_json = None

		while True:
			try:
				logger.info("Fetching live matches data...")

				# Hole Match-Daten vom BTP-Server (sync -> async)
				payload = await sync_to_async(
					matches_service.get_live_matches_payload,
					thread_sensitive=True,
				)()

				# Konvertiere zu JSON String (sortiert für Vergleichbarkeit)
				payload_json = json.dumps(
					payload, sort_keys=True, cls=DateTimeEncoder
				)

				# Sende nur wenn sich Daten geändert haben
				if payload_json != last_payload_json:
					logger.info("Sending update (data changed)")
					await self.send(text_data=payload_json)
					last_payload_json = payload_json
				else:
					logger.debug("No changes, skipping send")

				# Warte 30 Sekunden bis zum nächsten Poll
				await asyncio.sleep(30)

			except Exception as exc:
				# Logge Fehler und versuche es in 30 Sekunden erneut
				logger.error("Error in _send_updates: %s", exc, exc_info=True)
				await asyncio.sleep(30)


class NFCScannedConsumer(AsyncWebsocketConsumer):
	"""
	WebSocket Consumer für NFC-Scan Events

	Funktionsweise:
	1. Client verbindet sich zu ws://localhost/ws/nfc-scans/
	2. NFC-Scanner sendet POST-Request an /nfc/scan/
	3. Django sendet Nachricht via Channel Layer an alle verbundenen Clients
	4. Client empfängt den gescannten Link im Browser
	"""

	async def connect(self):
		"""
		Wird aufgerufen wenn ein Client sich verbindet
		Tritt der 'nfc_scans' Gruppe bei für Broadcasting
		"""
		self.channel_layer = get_channel_layer()
		self.group_name = "nfc_scans"

		# Tritt der Gruppe bei
		await self.channel_layer.group_add(self.group_name, self.channel_name)

		# Akzeptiere die WebSocket-Verbindung
		await self.accept()
		logger.info("NFC Scanner WebSocket connected")

	async def disconnect(self, close_code):
		"""
		Wird aufgerufen wenn ein Client disconnected
		Tritt der Gruppe aus
		"""
		if hasattr(self, "channel_layer") and hasattr(self, "group_name"):
			await self.channel_layer.group_discard(
				self.group_name, self.channel_name
			)
		logger.info("NFC Scanner WebSocket disconnected: %s", close_code)

	async def nfc_message_receive(self, event):
		"""
		Handler für Nachrichten von der 'nfc_scans' Gruppe

		Wird aufgerufen wenn das API-Endpoint eine Nachricht broadcastet
		Sendet die Daten an den WebSocket-Client

		Args:
			event: Dict mit { 'message': { 'uid': ..., 'url': ... } }
		"""
		message = event.get("message", {})

		# Sende die NFC-Daten an den Client
		await self.send(text_data=json.dumps(message))
		logger.debug("NFC message sent: %s", message)

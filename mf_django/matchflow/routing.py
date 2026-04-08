from django.urls import re_path

from .consumers import LiveMatchesConsumer, NFCScannedConsumer

websocket_urlpatterns = [
	re_path(r"ws/live-matches/$", LiveMatchesConsumer.as_asgi()),
	re_path(r"ws/nfc-scans/$", NFCScannedConsumer.as_asgi()),
]

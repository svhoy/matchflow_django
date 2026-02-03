from django.urls import re_path

from .consumers import LiveMatchesConsumer

websocket_urlpatterns = [
	re_path(r"ws/live-matches/$", LiveMatchesConsumer.as_asgi()),
]

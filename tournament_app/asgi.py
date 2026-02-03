"""
ASGI config for tournament_app project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/asgi/
"""

import os
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

from tournament_app.matchflow import routing as matchflow_routing

os.environ.setdefault(
	"DJANGO_SETTINGS_MODULE", "tournament_app.settings.local"
)

application = ProtocolTypeRouter(
	{
		"http": get_asgi_application(),
		"websocket": AuthMiddlewareStack(
			URLRouter(matchflow_routing.websocket_urlpatterns)
		),
	}
)

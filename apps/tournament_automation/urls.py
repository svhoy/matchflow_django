from django.urls import path

from .views import home, location, match

app_name = "tournament_automation"

urlpatterns = [
	path("", home.index, name="home"),
	path("courts", location.courts, name="courts"),
	path("liveticker", match.liveticker, name="liveticker"),
	path(
		"liveticker/<int:id>", match.match_liveticker, name="liveticker_match"
	),
	path(
		"liveticker/<int:id>/input",
		match.liveticker_form,
		name="liveticker_form",
	),
	# HTMX
	path("match_input", match.match_input, name="match_input"),
	path("match_ticker", match.match_ticker, name="match_ticker"),
]

from django.urls import path

from .views import home, location, match

app_name = "tournament_automation"

urlpatterns = [
	path("", home.index, name="home"),
	path("courts", location.courts, name="courts"),
	path("liveticker", match.liveticker_overview, name="liveticker_overview"),
	path(
		"liveticker/court/<int:court_id>",
		match.liveticker_court,
		name="liveticker_court",
	),
	path(
		"liveticker/match/<int:match_id>",
		match.liveticker_match,
		name="liveticker_match",
	),
	path(
		"liveticker/<int:court_id>/input",
		match.liveticker_form,
		name="liveticker_form",
	),
	# HTMX
	path("match_input/<int:match_id>", match.match_input, name="match_input"),
	path("match_ticker/<int:match_id>", match.match_score, name="match_score"),
]

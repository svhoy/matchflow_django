import autocron
from django.apps import AppConfig


class TournamentAutomationConfig(AppConfig):
	default_auto_field = "django.db.models.BigAutoField"
	name = "tournament_automation"

	def ready(self):
		autocron.start("tournament.db")

from django.contrib import admin

from ..models import Court, Gym, Match, Player, Tournament


@admin.register(Gym)
class GymAdmin(admin.ModelAdmin):
	pass


@admin.register(Court)
class CourtAdmin(admin.ModelAdmin):
	ordering = ["name"]


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
	pass


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
	ordering = ["lastname", "firstname"]
	list_display = ("lastname", "firstname")


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
	pass

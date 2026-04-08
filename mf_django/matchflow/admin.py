from django.contrib import admin
from . import models


@admin.register(models.GameRules)
class GameRulesAdmin(admin.ModelAdmin):
	"""Admin für Badminton-Spielregeln Konfiguration"""
	
	list_display = (
		"name",
		"min_points_to_win",
		"max_points_deuce",
		"min_point_difference",
		"is_active",
		"updated_at",
	)
	list_filter = ("is_active", "min_points_to_win", "updated_at")
	search_fields = ("name", "description")
	
	fieldsets = (
		("Grundkonfiguration", {
			"fields": ("name", "description", "is_active"),
		}),
		("Spielregeln", {
			"fields": (
				"min_points_to_win",
				"max_points_deuce",
				"min_point_difference",
			),
			"description": (
				"<strong>Vordefinierte Konfigurationen:</strong><br>"
				"<strong>Badminton 21er:</strong> 21 Punkte Min., 30 Max., 2er Vorsprung<br>"
				"<strong>Badminton 15er:</strong> 15 Punkte Min., 20 Max., 2er Vorsprung"
			),
		}),
		("Metadaten", {
			"fields": ("created_at", "updated_at"),
			"classes": ("collapse",),
		}),
	)
	
	readonly_fields = ("created_at", "updated_at")
	
	def save_model(self, request, obj, form, change):
		"""Setze alle anderen Regeln auf inaktiv, wenn diese aktiviert wird"""
		if obj.is_active:
			# Deaktiviere alle anderen
			models.GameRules.objects.exclude(pk=obj.pk).update(is_active=False)
		obj.save()


@admin.register(models.Player)
class PlayerAdmin(admin.ModelAdmin):
	"""Admin für Spieler"""
	
	list_display = ("firstname", "lastname")
	search_fields = ("firstname", "lastname")


@admin.register(models.Match)
class MatchAdmin(admin.ModelAdmin):
	"""Admin für Matches (Read-only)"""
	
	list_display = (
		"discipline_name",
		"round_name",
		"datetime",
		"winner",
		"result_confirmed",
	)
	list_filter = ("result_confirmed", "datetime")
	search_fields = ("discipline_name", "round_name")
	
	fieldsets = (
		("Match-Information", {
			"fields": (
				"discipline_name",
				"round_name",
				"datetime",
				"winner",
				"result_confirmed",
			),
		}),
		("Satzpunkte", {
			"fields": (
				("set_1_a", "set_1_b"),
				("set_2_a", "set_2_b"),
				("set_3_a", "set_3_b"),
			),
		}),
		("Spieler", {
			"fields": ("players",),
		}),
	)
	
	readonly_fields = (
		"discipline_name",
		"round_name",
		"datetime",
		"winner",
		"set_1_a",
		"set_1_b",
		"set_2_a",
		"set_2_b",
		"set_3_a",
		"set_3_b",
	)
	
	def has_add_permission(self, request):
		"""Matches können nur vom BTP-System erstellt werden"""
		return False
	
	def has_delete_permission(self, request, obj=None):
		"""Matches können nicht gelöscht werden"""
		return False

from django.db import models


class GameRules(models.Model):
	"""
	Badminton-Spielregeln konfigurierbar je Turnier/Event
	Definiert die Punkte-Regeln für Satzbewertung
	"""
	
	# Eindeutiger Name für diese Regelkonfiguration
	name = models.CharField(max_length=100, unique=True, default="Default")
	description = models.TextField(blank=True, help_text="Beschreibung der Regelkonfiguration")
	
	# Konfigurierbare Parameter
	min_points_to_win = models.IntegerField(
		default=21,
		help_text="Minimum Punkte, um einen Satz zu gewinnen (21 oder 15)"
	)
	max_points_deuce = models.IntegerField(
		default=30,
		help_text="Maximale Punkte bei Verlängerung/Deuce (30 für 21er, 20 für 15er)"
	)
	min_point_difference = models.IntegerField(
		default=2,
		help_text="Mindestpunkte-Abstand zum Gewinnen (normalerweise 2)"
	)
	
	# Aktiv Flag
	is_active = models.BooleanField(default=True, help_text="Ist diese Regelkonfiguration aktiv?")
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)
	
	class Meta:
		verbose_name = "Spielregel"
		verbose_name_plural = "Spielregeln"
		ordering = ["-is_active", "-updated_at"]
	
	def __str__(self):
		return f"{self.name} ({self.min_points_to_win}P bis {self.max_points_deuce}D)"
	
	def clean(self):
		"""Validiere die Regelparameter"""
		from django.core.exceptions import ValidationError
		
		if self.min_points_to_win not in [15, 21]:
			raise ValidationError(
				{"min_points_to_win": "Nur 15 oder 21 Punkte erlaubt."}
			)
		
		if self.min_points_to_win == 21 and self.max_points_deuce != 30:
			raise ValidationError(
				{"max_points_deuce": "Bei 21 Punkten muss Deuce bis 30 gehen."}
			)
		
		if self.min_points_to_win == 15 and self.max_points_deuce != 20:
			raise ValidationError(
				{"max_points_deuce": "Bei 15 Punkten muss Deuce bis 20 gehen."}
			)
		
		if self.min_point_difference not in [1, 2]:
			raise ValidationError(
				{"min_point_difference": "Nur 1 oder 2 Punkte Abstand erlaubt."}
			)


class Player(models.Model):
	firstname = models.CharField(max_length=50)
	lastname = models.CharField(max_length=50)

	def __str__(self):
		return f"{self.firstname} {self.lastname}"


class Match(models.Model):
	discipline_name = models.CharField(max_length=50, null=True)
	round_name = models.CharField(max_length=50, null=True)
	datetime = models.DateTimeField(null=True)
	players = models.ManyToManyField(Player, related_name="players")
	winner = models.IntegerField(default=0)
	result_confirmed = models.BooleanField(default=False)
	set_1_a = models.IntegerField(default=0)
	set_1_b = models.IntegerField(default=0)
	set_2_a = models.IntegerField(default=0)
	set_2_b = models.IntegerField(default=0)
	set_3_a = models.IntegerField(default=0)
	set_3_b = models.IntegerField(default=0)

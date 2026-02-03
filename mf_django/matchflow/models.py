from django.db import models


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

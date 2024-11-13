from django.db import models

from . import players


class Match(models.Model):
	discipline_name = models.CharField(max_length=50, null=True)
	round_name = models.CharField(max_length=50, null=True)
	datetime = models.DateTimeField(null=True)
	players = models.ManyToManyField(players.Player, related_name="players")

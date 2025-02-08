from django.db import models

from . import matches


class Gym(models.Model):
	name = models.CharField(max_length=50)
	courts = models.IntegerField()


class Court(models.Model):
	name = models.CharField(max_length=50)
	match = models.ForeignKey(
		matches.Match,
		related_name="matches",
		blank=True,
		null=True,
		on_delete=models.SET_NULL,
	)
	gym = models.ForeignKey(
		Gym,
		related_name="gym",
		on_delete=models.DO_NOTHING,
		blank=True,
		null=True,
	)

	def __str__(self):
		return self.name
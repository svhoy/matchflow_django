from django.shortcuts import render
from tournament_automation.models import Court


def courts(request):
	courts_model = Court.objects.all()
	courts = []
	for court in courts_model:
		oncourt_players = []
		if court.match:
			match = court.match
			players = match.players.all()
			for player in players:
				oncourt_players.append(f"{player.firstname} {player.lastname}")
		courts.append(
			{
				"id": court.id,
				"name": court.name,
				"teams": oncourt_players,
			}
		)
	return render(
		request,
		"tournament_automation/location/courts.html",
		{
			"courts": courts,
		},
	)

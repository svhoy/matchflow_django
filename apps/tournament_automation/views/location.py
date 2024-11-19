from django.shortcuts import render
from tournament_automation.models import Court

def courts(request):
	courts_model = Court.objects.all()
	courts = []
	for court in courts_model:
		courts.append(
			{
				"id": court.id,
				"name": court.name,
				"teams": ["Sven Hoyer", "Hans Wurst"],
			}
		)
	return render(
		request,
		"tournament_automation/location/courts.html",
		{
			"courts": courts,
		},
	)

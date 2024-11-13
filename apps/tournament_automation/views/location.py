from datetime import datetime

from django.shortcuts import render


def courts(request):
	time = datetime.now().strftime("%H:%M:%S")
	return render(
		request,
		"tournament_automation/location/courts.html",
		{
			"test": time,
		},
	)

from django.shortcuts import render


def courts(request):
	courts = [
		{"name": "Court 1", "teams": ["Sven Hoyer", "Kevin Beermann"]},
		{"name": "Court 2", "teams": ["Sven Boyer", "Kevin Heermann"]},
		{"name": "Court 3", "teams": ["Sven Noyer", "Kevin Deermann"]},
	]
	return render(
		request,
		"tournament_automation/location/courts.html",
		{
			"courts": courts,
		},
	)

from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from tournament_automation.models import Court

counter1 = 0
counter2 = 0


def liveticker(request):
	return render(request, "tournament_automation/match/index.html")


def match_liveticker(request, court_id):
	court = Court.objects.get(id=court_id)
	return render(
		request,
		"tournament_automation/match/match_liveticker.html",
		{
			"name": court.name,
			"id": court.id,
		},
	)


def match_ticker(request):
	return render(
		request,
		"tournament_automation/match/score.html",
		{
			"counter": [counter1, counter2],
		},
	)


# Liveticker Input


def liveticker_form(request, court_id):
	court = Court.objects.get(id=court_id)
	return render(
		request,
		"tournament_automation/match/input_form.html",
		{"court_name": court.name},
	)


@csrf_exempt
def match_input(request):
	global counter1, counter2
	button = request.POST.get("button")

	if button == "SpielerAP":
		counter1 += 1
	elif button == "SpielerAM" and counter1 > 0:
		counter1 -= 1
	elif button == "SpielerBP":
		counter2 += 1
	elif button == "SpielerBM" and counter2 > 0:
		counter2 -= 1

	return render(
		request,
		"tournament_automation/match/score.html",
		{
			"counter": [counter1, counter2],
		},
	)

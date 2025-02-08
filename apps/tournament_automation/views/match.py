from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from tournament_automation.models import Court, Match
from tournament_automation.utils import calc_score, get_actual_set


# Utils Functions
def update_score_input(match, request, fields):
	for field in fields:
		setattr(match, field, request.POST.get(field))


def update_score_button(sets, button, actual_set):
	# TODO: Refactor to check if set is finished before updating again
	actions = {
		"SpielerAP": lambda: sets[actual_set][0] + 1,
		"SpielerAM": lambda: max(sets[actual_set][0] - 1, 0),
		"SpielerBP": lambda: sets[actual_set][1] + 1,
		"SpielerBM": lambda: max(sets[actual_set][1] - 1, 0),
	}
	if button in actions:
		sets[actual_set][0 if "A" in button else 1] = actions[button]()


def get_oncourt_players(match):
	return [
		f"{player.firstname} {player.lastname}"
		for player in match.players.all()
	]


def liveticker_overview(request):
	return render(request, "tournament_automation/match/index.html")


def liveticker_court(request, court_id):
	court = get_object_or_404(Court, id=court_id)
	return render(
		request,
		"tournament_automation/match/liveticker.html",
		{
			"name": court.name,
			"court_id": court.id,
			"match_id": court.match_id,
			"result_confirmed": court.match.result_confirmed,
		},
	)


def liveticker_match(request, match_id=None):
	match = get_object_or_404(Match, id=match_id)
	return render(
		request,
		"tournament_automation/match/liveticker.html",
		{
			"name": "",
			"court_id": 0,
			"match_id": match.id,
			"result_confirmed": match.result_confirmed,
		},
	)


def match_score(request, match_id):
	match = get_object_or_404(Match, id=match_id)
	sets = [
		[match.set_1_a, match.set_1_b],
		[match.set_2_a, match.set_2_b],
		[match.set_3_a, match.set_3_b],
	]

	return render(
		request,
		"tournament_automation/match/match_score.html",
		{
			"teams": get_oncourt_players(match),
			"sets": sets,
			"actual_set": sets[get_actual_set(sets)],
			"score": calc_score(sets),
			"result_confirmed": match.result_confirmed,
		},
	)


# Liveticker Input


def liveticker_form(request, court_id):
	court = get_object_or_404(Court, id=court_id)
	match = court.match
	sets = []
	if match:
		sets = [
			[match.set_1_a, match.set_1_b],
			[match.set_2_a, match.set_2_b],
			[match.set_3_a, match.set_3_b],
		]
	score = calc_score(sets)
	game_finished = True if score[0] == 2 or score[1] == 2 else False
	return render(
		request,
		"tournament_automation/match/liveticker_form.html",
		{
			"match_id": match.id,
			"court_name": court.name,
			"game_finished": game_finished,
		},
	)


@csrf_exempt
def match_input(request, match_id):
	# TODO: Page will not turn to confrim page when we have a winner
	match = get_object_or_404(Match, id=match_id)

	if match.result_confirmed:
		redirect_url = reverse(
			"tournament_automation:liveticker_match",
			kwargs={"match_id": match_id},
		)
		response = HttpResponse(status=200)
		response["Hx-Redirect"] = redirect_url
		return response

	sets = [
		[match.set_1_a, match.set_1_b],
		[match.set_2_a, match.set_2_b],
		[match.set_3_a, match.set_3_b],
	]
	fields = ["set_1_a", "set_1_b", "set_2_a", "set_2_b", "set_3_a", "set_3_b"]
	button = request.POST.get("button")
	print(f"Button: {button}")
	# TODO: Check because ones Button is clicked button will remain in
	#  request.POST when trying update score with input
	if not button and any(request.POST.get(field) for field in fields):
		update_score_input(match, request, fields)
	elif button:
		actual_set = get_actual_set(sets)
		update_score_button(sets, button, actual_set)

		match.set_1_a, match.set_1_b = sets[0]
		match.set_2_a, match.set_2_b = sets[1]
		match.set_3_a, match.set_3_b = sets[2]

	score = calc_score(sets)
	match.winner = 1 if score[0] == 2 else 2 if score[1] == 2 else 0
	match.save()
	return render(
		None,
		"tournament_automation/match/match_input.html",
		{
			"match_id": match_id,
			"players": get_oncourt_players(match),
			"sets": sets,
			"winner": match.winner,
		},
	)

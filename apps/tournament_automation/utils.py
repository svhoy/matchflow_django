def get_set_winner(game_set):
	if (game_set[0] >= 21 and game_set[0] - game_set[1] >= 2) or game_set[
		0
	] == 30:
		return 1
	elif (game_set[1] >= 21 and game_set[1] - game_set[0] >= 2) or game_set[
		1
	] == 30:
		return 2
	else:
		return 0


def calc_score(sets):
	score = [0, 0]
	for game_set in sets:
		winner = get_set_winner(game_set)
		if winner == 1:
			score[0] += 1
		elif winner == 2:
			score[1] += 1
	return score


def get_actual_set(sets):
	for game_set in sets:
		get_set_winner(game_set)
		if get_set_winner(game_set) == 0:
			return sets.index(game_set)
	return -1

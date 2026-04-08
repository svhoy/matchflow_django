from django import forms

from . import models
from .match_service import get_active_game_rules


class TickerForm(forms.Form):
	class Meta:
		model = models.Match
		fields = [
			"set_1_a",
			"set_1_b",
			"set_2_a",
			"set_2_b",
			"set_3_a",
			"set_3_b",
		]

	set_1_a = forms.IntegerField(required=False, min_value=0)
	set_1_b = forms.IntegerField(required=False, min_value=0)
	set_2_a = forms.IntegerField(required=False, min_value=0)
	set_2_b = forms.IntegerField(required=False, min_value=0)
	set_3_a = forms.IntegerField(required=False, min_value=0)
	set_3_b = forms.IntegerField(required=False, min_value=0)

	def clean(self):
		cleaned_data = super().clean()
		errors: list[str] = []
		sets = [
			[cleaned_data.get("set_1_a"), cleaned_data.get("set_1_b")],
			[cleaned_data.get("set_2_a"), cleaned_data.get("set_2_b")],
			[cleaned_data.get("set_3_a"), cleaned_data.get("set_3_b")],
		]

		# Hole aktive Spielregeln
		rules = get_active_game_rules()
		min_points = rules["min_points_to_win"]
		max_points = rules["max_points_deuce"]
		min_diff = rules["min_point_difference"]

		def validate_set(score: list, set_nr: int) -> None:
			score_a, score_b = score
			if score_a is None and score_b is None:
				return

			# Ein Satz wird bei min_points oder mehr Punkten gewonnen
			# (mit min_diff Punkten Vorsprung)
			if score_a >= min_points or score_b >= min_points:
				diff = abs(score_a - score_b)
				if diff < min_diff and max(score_a, score_b) < max_points:
					errors.append(
						f"Satz {set_nr}: Ein Satz muss mit {min_diff} "
						f"Punkt(en) Vorsprung gewonnen werden."
					)
				if max(score_a, score_b) > max_points:
					errors.append(f"Satz {set_nr}: Maximal {max_points} Punkte erlaubt.")
			else:
				errors.append(
					f"Satz {set_nr}: Ein Satz wird bei {min_points} "
					f"oder mehr Punkten gewonnen."
				)

		match_score = [0, 0]
		for i, set_score in enumerate(sets):
			validate_set(set_score, i + 1)
			# Set score if is valid or not because the error is already append
			# we just like to check the rest of the form to give the user
			# feedback about all errors at once
			if set_score[0] > set_score[1]:
				match_score[0] += 1
			else:
				match_score[1] += 1
			if i == 1 and (match_score[0] == 2 or match_score[1] == 2):
				# check after two sets if a third set has to be played
				if sets[2][0] != 0 or sets[2][1] != 0:
					errors.append(
						"Satz 3: Ein dritter Satz muss nicht gespielt werden."
					)
				break

		if errors:
			raise forms.ValidationError(errors)

		return cleaned_data

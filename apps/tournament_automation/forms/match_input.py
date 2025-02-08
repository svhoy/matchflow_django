from django import forms
from tournament_automation.models import Match


class MatchForm(forms.ModelForm):
	class Meta:
		model = Match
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

		def validate_set(score: list, set_nr: int) -> None:
			score_a, score_b = score
			if score_a is None and score_b is None:
				return

			# Ein Satz wird bei 21 oder mehr Punkten gewonnen
			# (mit 2 Punkten Vorsprung)
			if score_a >= 21 or score_b >= 21:
				diff = abs(score_a - score_b)
				if diff < 2 and max(score_a, score_b) < 30:
					errors.append(
						f"Satz {set_nr}: Ein Satz muss mit 2 "
						f"Punkten Vorsprung gewonnen werden."
					)
				if max(score_a, score_b) > 30:
					errors.append(f"Satz {set_nr}: Maximal 30 Punkte erlaubt.")
			else:
				errors.append(
					f"Satz {set_nr}: Ein Satz wird bei 21 "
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

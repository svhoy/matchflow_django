from django.test import TestCase
from tournament_automation.forms import MatchForm


class MatchFormTest(TestCase):
	def test_valid_form(self):
		form = MatchForm(
			data={
				"set_1_a": 21,
				"set_1_b": 19,
				"set_2_a": 20,
				"set_2_b": 22,
				"set_3_a": 21,
				"set_3_b": 19,
			}
		)
		self.assertTrue(form.is_valid())

	def test_invalid_scores_no_two_point_lead(self):
		form = MatchForm(
			data={
				"set_1_a": 21,
				"set_1_b": 20,
				"set_2_a": 20,
				"set_2_b": 22,
				"set_3_a": 21,
				"set_3_b": 19,
			}
		)
		self.assertFalse(form.is_valid())
		self.assertEqual(
			form.errors,
			{
				"__all__": [
					"Satz 1: Ein Satz muss mit 2 Punkten Vorsprung gewonnen werden."
				]
			},
		)

	def test_invalid_scores_over_30(self):
		form = MatchForm(
			data={
				"set_1_a": 29,
				"set_1_b": 31,
				"set_2_a": 20,
				"set_2_b": 22,
				"set_3_a": 0,
				"set_3_b": 0,
			}
		)
		self.assertFalse(form.is_valid())
		self.assertEqual(
			form.errors,
			{"__all__": ["Satz 1: Maximal 30 Punkte erlaubt."]},
		)

	def test_invalid_scores_over_30_and_two_point_lead(self):
		form = MatchForm(
			data={
				"set_1_a": 31,
				"set_1_b": 29,
				"set_2_a": 21,
				"set_2_b": 20,
				"set_3_a": 0,
				"set_3_b": 0,
			}
		)
		self.assertFalse(form.is_valid())
		self.assertEqual(
			form.errors,
			{
				"__all__": [
					"Satz 1: Maximal 30 Punkte erlaubt.",
					"Satz 2: Ein Satz muss mit 2 Punkten Vorsprung gewonnen werden.",
				]
			},
		)

	def test_invalid_third_set(self):
		form = MatchForm(
			data={
				"set_1_a": 21,
				"set_1_b": 19,
				"set_2_a": 22,
				"set_2_b": 20,
				"set_3_a": 21,
				"set_3_b": 19,
			}
		)
		self.assertFalse(form.is_valid())
		self.assertEqual(
			form.errors,
			{
				"__all__": [
					"Satz 3: Ein dritter Satz muss nicht gespielt werden."
				]
			},
		)

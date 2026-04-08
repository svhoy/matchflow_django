def role_flags(request):
	user = getattr(request, "user", None)
	if not user or not user.is_authenticated:
		return {
			"is_result_only": False,
			"is_spiele_only": False,
			"is_superuser": False,
		}

	has_result = user.groups.filter(name="ErgebnisEingabe").exists()
	has_spiele = user.groups.filter(name="SpieleAnsicht").exists()

	return {
		"is_result_only": has_result and not has_spiele,
		"is_spiele_only": has_spiele and not has_result,
		"is_superuser": user.is_superuser,
	}

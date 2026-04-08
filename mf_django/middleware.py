from django.conf import settings
from django.shortcuts import redirect

from .matchflow.permissions import ROLE_RESULT_INPUT, ROLE_SPIELE_VIEW


class LoginRequiredMiddleware:
	def __init__(self, get_response):
		self.get_response = get_response

	def __call__(self, request):
		path = request.path

		public_prefixes = (
			settings.LOGIN_URL,
			"/accounts/",
			"/admin/",
			"/static/",
			"/media/",
			"/favicon.ico",
		)

		is_public = any(path.startswith(prefix) for prefix in public_prefixes)

		if not request.user.is_authenticated and not is_public:
			return redirect(f"{settings.LOGIN_URL}?next={path}")

		if request.user.is_authenticated and not request.user.is_superuser:
			has_result_role = request.user.groups.filter(
				name=ROLE_RESULT_INPUT
			).exists()
			has_spiele_role = request.user.groups.filter(
				name=ROLE_SPIELE_VIEW
			).exists()

			is_result_only_user = has_result_role and not has_spiele_role
			if is_result_only_user:
				result_allowed = (
					path.startswith("/ergebnis_eintragen/")
					or path.startswith("/ergebnis/")
					or path.startswith("/nfc/scan/")
					or path == "/"
				)
				if not result_allowed and not is_public:
					return redirect("/ergebnis_eintragen/")

			is_spiele_only_user = has_spiele_role and not has_result_role
			if is_spiele_only_user:
				spiele_allowed = (
					path.startswith("/felder/")
					or path.startswith("/naechste/")
					or path == "/"
				)
				if not spiele_allowed and not is_public:
					return redirect("/felder/")

		return self.get_response(request)

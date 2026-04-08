from functools import wraps

from django.http import HttpResponseForbidden

ROLE_RESULT_INPUT = "ErgebnisEingabe"
ROLE_SPIELE_VIEW = "SpieleAnsicht"


def has_role(user, role_name):
	if not user.is_authenticated:
		return False
	if user.is_superuser:
		return True
	return user.groups.filter(name=role_name).exists()


def role_required(*role_names):
	def decorator(view_func):
		@wraps(view_func)
		def wrapped(request, *args, **kwargs):
			if not request.user.is_authenticated:
				return HttpResponseForbidden("Login erforderlich")
			if request.user.is_superuser:
				return view_func(request, *args, **kwargs)
			if request.user.groups.filter(name__in=role_names).exists():
				return view_func(request, *args, **kwargs)
			return HttpResponseForbidden("Keine Berechtigung für diese Seite")

		return wrapped

	return decorator

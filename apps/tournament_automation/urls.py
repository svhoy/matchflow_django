from django.urls import path

from .views import home, location

app_name = "tournament_automation"

urlpatterns = [
	path("", home.index, name="home"),
	path("courts", location.courts, name="courts"),
]

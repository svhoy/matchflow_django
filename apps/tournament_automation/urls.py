from django.urls import path

from .views import home


app_name = "tournament_automation"

urlpatterns = [
    path("", home.index, name="home")
]

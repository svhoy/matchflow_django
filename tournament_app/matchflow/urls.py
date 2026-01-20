from django.urls import path

from . import views

urlpatterns = [
	path("", views.index, name="home"),
	path("urkunden/", views.urkunden, name="urkunden"),
]

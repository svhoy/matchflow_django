from django.shortcuts import render
from django.views.generic import FormView

from .forms import TickerForm


# Create your views here.
def index(request):
	return render(request, "matchflow/index.html")


class TickerFormView(FormView):
	template_name = "matchflow/ticker_form.html"


def urkunden(request):
	return render(request, "matchflow/urkunden.html")

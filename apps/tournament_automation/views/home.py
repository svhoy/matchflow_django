from django.shortcuts import render


def index(request):
	return render(request, 'tournament_automation/index.html')

import pytest
from django.urls import reverse

def test_views(client):
	url = reverse('tournament_automation:home')
	response = client.get(url)
	assert response.status_code == 200
	assert b'Welcome to Tournament Automation' in response.content

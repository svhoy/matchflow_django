import autocron
from btp_connector import BTPConnector
from btp_connector.utils import btp_msg, btp_utils
from django.apps import apps

btp_conn = BTPConnector("127.0.0.1", 9901)


def set_tournament_info(name: str):
	tournament = apps.get_model("tournament_automation", "Tournament")
	tournament.objects.update_or_create(
		id=1,
		defaults={"name": name},
	)


def set_courts(courts):
	for court in courts:
		court_mod = apps.get_model("tournament_automation", "Court")
		court_mod.objects.update_or_create(
			id=court["ID"],
			defaults={"name": court["Name"], "match": None},
		)


def set_players(players):
	for player in players:
		player_mod = apps.get_model("tournament_automation", "Player")
		player_mod.objects.update_or_create(
			id=player["ID"],
			defaults={
				"firstname": player["Firstname"],
				"lastname": player["Lastname"],
			},
		)


def set_matches(matches):
	for match in matches:
		match_mod = apps.get_model("tournament_automation", "Match")
		match_mod.objects.update_or_create(
			id=match["ID"],
			defaults={
				"round_name": match["RoundName"],
				"discipline_name": match["discipline_name"],
				"datetime": None,
			},
		)


def fetch_tournament_data(msg):
	set_tournament_info(msg["Settings"]["Setting"][2]["Value"])
	set_courts(msg["Courts"]["Court"])
	set_players(msg["Players"]["Player"])
	matches = btp_utils.get_matches_with_player(msg)
	set_matches(matches)


# @autocron.cron("* * * * *")
# def btp_courts():
# 	print("BTP Test")
#
#
# def btp_init():
# 	print("BTP Init")
# 	try:
# 		btp_conn.connect()
# 		btp_conn.send(btp_msg.get_login_dict())
# 		btp_conn.set_reply_callback(fetch_tournament_data)
# 		btp_conn.send(btp_msg.get_tournament_info_dict())
# 	except Exception as e:
# 		print(f"Error: {e}")
# 	finally:
# 		btp_conn.disconnect()

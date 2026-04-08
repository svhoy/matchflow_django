"""
Service für die Integration von tournament_certificates in Django.
Generiert Urkunden-PDFs und gibt sie als Bytes zurück.
"""

import io
import logging
from pathlib import Path

from btp_connector.utils import btp_utils

# Importiere tournament_certificates Module
from tournament_certificates.btp_service import BTPService
from tournament_certificates.certificates import Certificate
from tournament_certificates.settings import (
	get_settings,
)
from tournament_certificates.utils import (
	get_full_discipline_name,
	get_winner,
)
from weasyprint import CSS, HTML

logger = logging.getLogger(__name__)


class CertificateGeneratorService:
	"""Service zum Generieren von Urkunden-PDFs."""

	def __init__(self):
		"""Initialisiere den Service mit BTP-Verbindung."""
		self.btp_service = BTPService()
		self.certificate = Certificate()

	def get_disciplines(self, tournament_info: dict) -> list:
		"""
		Hole alle verfügbaren Disziplinen aus den Turnierdaten.

		Args:
			tournament_info: Die BTP Tournament Info Message

		Returns:
			Liste der Disziplinen mit ID und Name
		"""
		try:
			disciplines = btp_utils.get_disciplines(
				tournament_info["Result"]["Tournament"]
			)
			return disciplines
		except Exception as e:
			logger.error(f"Fehler beim Laden der Disziplinen: {e}")
			return []

	def generate_certificate_pdf(
		self, tournament_info: dict, discipline_id: int
	) -> tuple:
		"""
		Generiere ein Urkunden-PDF für eine Disziplin.

		Args:
			tournament_info: Die BTP Tournament Info Message
			discipline_id: Die ID der Disziplin

		Returns:
			Tuple: (pdf_bytes, filename)

		Raises:
			ValueError: Falls Disziplin nicht gefunden oder keine Winner
		"""
		try:
			# Finde Disziplin
			disciplines = self.get_disciplines(tournament_info)
			discipline = next(
				(d for d in disciplines if d["ID"] == discipline_id), None
			)

			if not discipline:
				raise ValueError(
					f"Disziplin mit ID {discipline_id} nicht gefunden"
				)

			# Hole Draws und finde Draw für diese Event/Disziplin
			draws = btp_utils.get_draws(
				tournament_info["Result"]["Tournament"]
			)
			draw = next(
				(e for e in draws if e["EventID"] == discipline_id), None
			)

			if not draw:
				raise ValueError(
					f"Draw für Disziplin {discipline_id} nicht gefunden"
				)

			# Berechne Winner
			winner = get_winner(tournament_info, draw)

			if not winner:
				raise ValueError(
					f"Keine Winner für Disziplin {discipline['Name']} gefunden"
				)

			# Generiere PDF in Memory
			pdf_bytes = self._create_certificate_pdf(
				winner, get_full_discipline_name(discipline["Name"])
			)

			filename = f"{discipline['Name'].replace(' ', '_')}.pdf"

			return pdf_bytes, filename

		except Exception as e:
			logger.error(f"Fehler beim Generieren der Urkunde: {e}")
			raise

	def _create_certificate_pdf(self, winners: dict, discipline: str) -> bytes:
		"""
		Generiere eine Urkunden-PDF in Memory.

		Args:
			winners: Dict mit Platzzuordnungen {"1": [players], "2": [...], ...}
			discipline: Name der Disziplin

		Returns:
			PDF als Bytes
		"""
		from jinja2 import Environment, FileSystemLoader

		# Template-Verzeichnis von tournament_certificates
		template_dir = (
			Path(__file__).parent.parent.parent
			/ "tournament_certificates"
			/ "templates"
		)

		env = Environment(loader=FileSystemLoader(str(template_dir)))
		settings = get_settings()

		# Render HTML
		main_template = env.get_template("html/main.html")
		css_template = env.get_template("style/style.css")

		pages_html = self._create_pages_html(
			env, winners, discipline, settings
		)

		html_str = main_template.render(pages=pages_html)
		css_str = CSS(string=css_template.render())

		# Konvertiere zu PDF in Memory
		html_obj = HTML(string=html_str)
		pdf_bytes = io.BytesIO()

		html_obj.write_pdf(pdf_bytes, stylesheets=[css_str])
		pdf_bytes.seek(0)

		return pdf_bytes.getvalue()

	def _create_pages_html(
		self, env, winners: dict, discipline: str, settings: dict
	) -> str:
		"""Erstelle HTML-String für alle Platzierungen."""
		pages_html = ""

		for place in ["1", "2", "3"]:
			if place in winners:
				page_html = self._create_page_html(
					env, int(place), winners[place], discipline, settings
				)
				if pages_html:
					pages_html += "\n<div class='page-break'></div>\n"
				pages_html += page_html

		return pages_html

	def _create_page_html(
		self, env, place: int, players: list, discipline: str, settings: dict
	) -> str:
		"""Erstelle HTML für eine einzelne Platzierung."""
		import pathlib

		page_template = env.get_template("html/page.html")
		winner_template = env.get_template("html/winner.html")

		# Bestimme Style basierend auf Single/Double
		if len(players) < 2:
			style_template = env.get_template("style/style_single.css")
		else:
			style_template = env.get_template("style/style_double.css")

		# Winner HTML
		winner_html = winner_template.render(winners=players)

		# Image URIs
		bg_path = pathlib.Path(settings["bg_img"]).absolute().as_uri()
		sign_left_img = (
			pathlib.Path(settings["sign_left_img"]).absolute().as_uri()
		)
		sign_right_img = (
			pathlib.Path(settings["sign_right_img"]).absolute().as_uri()
		)

		# Render Page
		page_html = page_template.render(
			place=place,
			winner=winner_html,
			discipline=discipline,
			settings=settings,
			bg_img=bg_path,
			sign_left_img=sign_left_img,
			sign_right_img=sign_right_img,
		)

		return page_html

	def get_settings(self) -> dict:
		"""Hole aktuelle Settings."""
		return get_settings()

	def update_settings(self, settings_dict: dict) -> None:
		"""Update Settings."""
		current = get_settings()
		current.update(settings_dict)
		import json

		with open("config/settings.json", "w") as f:
			json.dump(current, f, indent=4)

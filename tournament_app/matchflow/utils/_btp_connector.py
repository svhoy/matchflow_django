from btp_connector import BTPConnector
from django.conf import settings

btp_connector = BTPConnector(settings.BTP_IP)

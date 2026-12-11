"""Costanti dell'integrazione Aruba Fibra."""

DOMAIN = "aruba_fibra"
NAME = "Aruba Fibra"

CONF_SERVER = "server"
CONF_PORT = "port"
CONF_FOLDER = "folder"
CONF_SENDER = "sender"
CONF_SCAN_HOURS = "scan_hours"

DEFAULT_SERVER = "imap.gmail.com"
DEFAULT_PORT = 993
DEFAULT_FOLDER = "INBOX"
DEFAULT_SENDER = "staff.aruba.it"
DEFAULT_SCAN_HOURS = 6

# Le fatture vengono cercate solo tra le mail con questo testo nell'oggetto.
SUBJECT_KEYWORD = "fattura"

STORAGE_VERSION = 1
PDF_DIR = "aruba_fibra"  # sotto /config

STATIC_URL = "/aruba_fibra_static"
CARD_FILE = "aruba-invoice-card.js"
PDF_API = "/api/aruba_fibra/pdf"

MAX_ATTR_INVOICES = 36  # fatture riportate negli attributi del sensore dettagli

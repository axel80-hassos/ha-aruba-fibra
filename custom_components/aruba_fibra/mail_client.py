"""Lettura delle mail di Aruba via IMAP (sincrono: va eseguito in executor)."""

from __future__ import annotations

from dataclasses import dataclass, field
import email
from email.header import decode_header, make_header
from email.message import Message
import imaplib
import logging
import re

_LOGGER = logging.getLogger(__name__)

_CHUNK = 50


class MailAuthError(Exception):
    """Credenziali IMAP rifiutate."""


class MailConnectError(Exception):
    """Server IMAP non raggiungibile o cartella inesistente."""


@dataclass
class ArubaMail:
    """Una mail di fattura con i suoi allegati PDF."""

    message_id: str
    subject: str
    date: str | None
    pdfs: list[tuple[str, bytes]] = field(default_factory=list)


def _quote(folder: str) -> str:
    if folder.startswith('"') or not re.search(r'[\s"()\[\]]', folder):
        return folder
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except (UnicodeDecodeError, LookupError):
        return value


def _connect(server: str, port: int, user: str, password: str, folder: str) -> imaplib.IMAP4_SSL:
    try:
        conn = imaplib.IMAP4_SSL(server, port, timeout=30)
    except (OSError, imaplib.IMAP4.error) as err:
        raise MailConnectError(f"Connessione a {server}:{port} fallita: {err}") from err
    try:
        conn.login(user, password)
    except imaplib.IMAP4.error as err:
        conn.logout()
        raise MailAuthError(str(err)) from err
    typ, _ = conn.select(_quote(folder), readonly=True)
    if typ != "OK":
        conn.logout()
        raise MailConnectError(f"Cartella '{folder}' non trovata")
    return conn


def check_login(server: str, port: int, user: str, password: str, folder: str) -> None:
    """Verifica credenziali e cartella (usato dal config flow)."""
    conn = _connect(server, port, user, password, folder)
    conn.logout()


def _pdf_parts(msg: Message) -> list[tuple[str, bytes]]:
    out: list[tuple[str, bytes]] = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        filename = _decode(part.get_filename())
        ctype = part.get_content_type()
        if ctype == "application/pdf" or filename.lower().endswith(".pdf"):
            payload = part.get_payload(decode=True)
            if payload:
                out.append((filename or "fattura.pdf", payload))
    return out


def fetch_invoices(
    server: str,
    port: int,
    user: str,
    password: str,
    folder: str,
    sender: str,
    keyword: str,
    seen: set[str],
) -> list[ArubaMail]:
    """Restituisce le mail di fattura non ancora elaborate.

    Le mail non vengono segnate come lette (BODY.PEEK, cartella in sola lettura).
    """
    conn = _connect(server, port, user, password, folder)
    try:
        typ, data = conn.uid("SEARCH", None, "FROM", f'"{sender}"')
        if typ != "OK":
            raise MailConnectError("Ricerca IMAP fallita")
        uids = data[0].split() if data and data[0] else []
        _LOGGER.debug("Trovate %d mail da %s", len(uids), sender)

        nuovi: list[tuple[bytes, str, str, str | None]] = []
        for i in range(0, len(uids), _CHUNK):
            chunk = b",".join(uids[i : i + _CHUNK])
            typ, data = conn.uid(
                "FETCH",
                chunk,
                "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID SUBJECT DATE)])",
            )
            if typ != "OK":
                continue
            for item in data:
                if not isinstance(item, tuple):
                    continue
                uid_m = re.search(rb"UID (\d+)", item[0])
                if not uid_m:
                    continue
                hdr = email.message_from_bytes(item[1])
                subject = _decode(hdr.get("Subject"))
                msgid = (hdr.get("Message-ID") or "").strip() or f"uid-{uid_m.group(1).decode()}"
                if keyword.lower() not in subject.lower() or msgid in seen:
                    continue
                nuovi.append((uid_m.group(1), msgid, subject, hdr.get("Date")))

        risultati: list[ArubaMail] = []
        for uid, msgid, subject, date in nuovi:
            typ, data = conn.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((x[1] for x in data or [] if isinstance(x, tuple)), None)
            if typ != "OK" or raw is None:
                _LOGGER.warning("Impossibile scaricare la mail '%s'", subject)
                continue
            msg = email.message_from_bytes(raw)
            risultati.append(ArubaMail(msgid, subject, date, _pdf_parts(msg)))
        return risultati
    finally:
        try:
            conn.logout()
        except (OSError, imaplib.IMAP4.error):
            pass

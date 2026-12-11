"""Parser delle fatture PDF di Aruba.it.

Non dipende da Home Assistant: riceve i byte del PDF e restituisce un dict.
I dati personali (indirizzo, codice fiscale, IBAN) non vengono estratti.
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
import re
from typing import Any

_NUM = r"-?\d{1,3}(?:\.\d{3})*,\d{2}"
_DATE = r"\d{2}/\d{2}/\d{4}"

RE_HEADER = re.compile(rf"Fattura\s+(\d{{8,}})\s+({_DATE})")
RE_NUMERO_FALLBACK = re.compile(r"del documento\s+(\d{8,})")
RE_SCADENZA = re.compile(
    rf"Scadenze di Pagamento\s+({_DATE})\s+€\s*({_NUM})", re.S
)
RE_PAGAMENTO = re.compile(r"Pagamento\s*\n\s*(.+?)\s*\n")
RE_IMPONIBILE = re.compile(rf"TOTALE FATTURA.*?Imponibile\s+€\s*({_NUM})", re.S)
RE_IMPOSTA = re.compile(rf"TOTALE FATTURA.*?Imposta\s+€\s*({_NUM})", re.S)
RE_TOTALE = re.compile(rf"TOTALE FATTURA.*?Totale\s+€\s*({_NUM})", re.S)
RE_TOTALE_DA_PAGARE = re.compile(rf"Totale da Pagare\s+€\s*({_NUM})")
RE_PAGATA = re.compile(r"FATTURA\s+GI[AÀ]'?\s+PAGATA", re.I)
RE_VOCE = re.compile(
    rf"(?P<codice>[A-Z0-9]+(?:_[A-Z0-9]+){{2,}})\s+"
    rf"N\S?\s*ordine\s+(?P<ordine>\d+)\s+"
    rf"(?P<descrizione>.+?)\s+"
    rf"(?:da\s+(?P<da>{_DATE})\s+a\s+(?P<a>{_DATE})\s+)?"
    rf"(?P<um>[A-Z]{{2,3}})\s+(?P<qta>\d+(?:,\d+)?)\s+"
    rf"€\s*(?P<valore>{_NUM})\s+€\s*(?P<sconto>{_NUM})\s+"
    rf"(?P<iva>\w+)\s+€\s*(?P<imponibile>{_NUM})",
    re.S,
)
RE_MESE_TRAFFICO = re.compile(r"Mese Traffico:\s*(\d{2}/\d{4})")
RE_CHIAMATE = re.compile(r"Numero Chiamate:\s*(\d+)")
RE_DURATA = re.compile(r"Durata Totale:\s*(\d{1,3}:\d{2}:\d{2})")


class ArubaParseError(Exception):
    """Il PDF non sembra una fattura Aruba leggibile."""


def eur(value: str) -> float:
    """'1.234,56' -> 1234.56"""
    return float(value.replace(".", "").replace(",", "."))


def iso(value: str | None) -> str | None:
    """'30/11/2026' -> '2026-11-30'"""
    if not value:
        return None
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat()


def pdf_text(data: bytes) -> str:
    """Testo di tutte le pagine del PDF."""
    from pypdf import PdfReader  # import qui: HA lo installa dai requirements

    reader = PdfReader(BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def parse_text(text: str) -> dict[str, Any]:
    """Estrae i campi della fattura dal testo del PDF."""
    header = RE_HEADER.search(text)
    if header:
        numero, data = header.group(1), iso(header.group(2))
    else:
        fallback = RE_NUMERO_FALLBACK.search(text)
        if not fallback:
            raise ArubaParseError("Numero fattura non trovato")
        numero, data = fallback.group(1), None

    totale_m = RE_TOTALE.search(text) or RE_TOTALE_DA_PAGARE.search(text)
    if not totale_m:
        raise ArubaParseError(f"Totale non trovato nella fattura {numero}")

    voci: list[dict[str, Any]] = []
    for m in RE_VOCE.finditer(text):
        voci.append(
            {
                "codice": m["codice"],
                "ordine": m["ordine"],
                "descrizione": " ".join(m["descrizione"].split()),
                "da": iso(m["da"]),
                "a": iso(m["a"]),
                "quantita": eur(m["qta"]) if "," in m["qta"] else int(m["qta"]),
                "valore": eur(m["valore"]),
                "sconto": eur(m["sconto"]),
                "imponibile": eur(m["imponibile"]),
            }
        )

    inizi = sorted(v["da"] for v in voci if v["da"])
    fini = sorted(v["a"] for v in voci if v["a"])
    scadenza = RE_SCADENZA.search(text)
    pagamento = RE_PAGAMENTO.search(text)
    imponibile = RE_IMPONIBILE.search(text)
    imposta = RE_IMPOSTA.search(text)
    mese = RE_MESE_TRAFFICO.search(text)
    chiamate = RE_CHIAMATE.search(text)
    durata = RE_DURATA.search(text)

    principale = next(
        (v for v in voci if v["codice"].startswith("FIB_FIB_") and v["valore"] > 0),
        next((v for v in voci if v["valore"] > 0), None),
    )

    return {
        "numero": numero,
        "data": data,
        "importo_totale": eur(totale_m.group(1)),
        "imponibile": eur(imponibile.group(1)) if imponibile else None,
        "imposta": eur(imposta.group(1)) if imposta else None,
        "scadenza": iso(scadenza.group(1)) if scadenza else None,
        "pagamento": pagamento.group(1).strip() if pagamento else None,
        "pagata": bool(RE_PAGATA.search(text)),
        "periodo_da": inizi[0] if inizi else None,
        "periodo_a": fini[-1] if fini else None,
        "fibra": any(v["codice"].startswith("FIB_") for v in voci),
        "servizio": principale["descrizione"] if principale else None,
        "voci": voci,
        "mese_traffico": mese.group(1) if mese else None,
        "numero_chiamate": int(chiamate.group(1)) if chiamate else None,
        "durata_chiamate": durata.group(1) if durata else None,
    }


def parse_pdf(data: bytes) -> dict[str, Any]:
    """Byte del PDF -> dati della fattura."""
    return parse_text(pdf_text(data))

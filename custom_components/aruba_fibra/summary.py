"""Calcoli sulle fatture salvate (senza dipendenze da Home Assistant)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

MESI = ["Gen", "Feb", "Mar", "Apr", "Mag", "Giu", "Lug", "Ago", "Set", "Ott", "Nov", "Dic"]


IVA = 0.22


def importo_fibra(f: dict[str, Any]) -> float:
    """Quota Fibra di una fattura: tutto il totale se contiene solo voci FIB_,
    altrimenti l'imponibile delle voci FIB_ più IVA."""
    voci = f.get("voci") or []
    fib = [v for v in voci if v["codice"].startswith("FIB_")]
    if not fib:
        return 0.0
    if len(fib) == len(voci):
        return f["importo_totale"]
    return round(sum(v["imponibile"] for v in fib) * (1 + IVA), 2)


def ordina(invoices: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Fatture dalla più recente alla più vecchia."""
    return sorted(
        invoices.values(),
        key=lambda f: (f.get("data") or "", f.get("numero") or ""),
        reverse=True,
    )


def periodo_label(da: str | None, a: str | None) -> str | None:
    """'2026-11-17','2026-12-17' -> 'Nov - Dic 2026'"""
    if not da or not a:
        return None
    d1, d2 = date.fromisoformat(da), date.fromisoformat(a)
    if d1.year == d2.year:
        if d1.month == d2.month:
            return f"{MESI[d1.month - 1]} {d2.year}"
        return f"{MESI[d1.month - 1]} - {MESI[d2.month - 1]} {d2.year}"
    return f"{MESI[d1.month - 1]} {d1.year} - {MESI[d2.month - 1]} {d2.year}"


def _piu_un_mese(d: date) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    for giorno in (d.day, 30, 29, 28):
        try:
            return date(y, m, giorno)
        except ValueError:
            continue
    raise ValueError(d)


def prossimo_addebito(ultima: dict[str, Any] | None, oggi: date) -> str | None:
    """Il canone è anticipato: il prossimo prelievo cade alla fine del periodo
    dell'ultima fattura. Se quella data è passata (mail mancante) si va avanti
    di un mese alla volta."""
    if not ultima or not ultima.get("periodo_a"):
        return None
    d = date.fromisoformat(ultima["periodo_a"])
    while d < oggi:
        d = _piu_un_mese(d)
    return d.isoformat()


def riepilogo(invoices: dict[str, dict[str, Any]], oggi: date | None = None) -> dict[str, Any]:
    """Valori mostrati dai sensori."""
    oggi = oggi or date.today()
    lista = ordina(invoices)
    # I sensori della Fibra usano solo le fatture con voci FIB_*. Le altre
    # (PEC, domini, hosting...) restano in archivio e nella card.
    fibra = [f for f in lista if f.get("fibra")] or lista
    altre = [f for f in lista if f not in fibra]
    ultima = fibra[0] if fibra else None

    anno = [f for f in fibra if (f.get("data") or "").startswith(str(oggi.year))]
    altre_anno = [f for f in altre if (f.get("data") or "").startswith(str(oggi.year))]
    mesi: dict[str, float] = {}
    for f in sorted(anno, key=lambda x: x["data"]):
        m = MESI[int(f["data"][5:7]) - 1]
        mesi[m] = round(mesi.get(m, 0) + importo_fibra(f), 2)

    limite = (oggi - timedelta(days=365)).isoformat()
    ultimi12 = [importo_fibra(f) for f in fibra if (f.get("data") or "") > limite]

    non_pagate = [f for f in lista if not f.get("pagata")]
    scadenze = sorted(
        f["scadenza"] for f in non_pagate if f.get("scadenza") and f["scadenza"] >= oggi.isoformat()
    )

    return {
        "lista": lista,
        "ultima": ultima,
        "spesa_anno": round(sum(importo_fibra(f) for f in anno), 2),
        "mesi_anno": mesi,
        "fatture_anno": len(anno),
        "altri_servizi_anno": round(
            sum(f["importo_totale"] for f in altre_anno)
            + sum(f["importo_totale"] - importo_fibra(f) for f in anno),
            2,
        ),
        "fatture_altri_servizi": len(altre),
        "media_mensile": round(sum(ultimi12) / len(ultimi12), 2) if ultimi12 else None,
        "da_pagare": round(sum(f["importo_totale"] for f in non_pagate), 2),
        "non_pagate": len(non_pagate),
        "prossima_scadenza": scadenze[0] if scadenze else None,
        "prossimo_addebito": prossimo_addebito(ultima, oggi),
        "totale": round(sum(f["importo_totale"] for f in lista), 2),
    }

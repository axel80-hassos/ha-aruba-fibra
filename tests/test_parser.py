"""Test del parser e dei calcoli (senza Home Assistant): python -m pytest tests"""

from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "aruba_fibra"))

import parser as aruba  # noqa: E402
from summary import periodo_label, riepilogo  # noqa: E402

# Testo come lo estrae pypdf da una fattura reale (dati personali sostituiti).
TESTO = """ARUBA SPA
Pagina 1 del documento 1000261000564845
Intestatario Documento
MARIO ROSSI
Documento Numero Del Divisa Vostro Riferimento Pag.
Fattura 1000261000564845 30/11/2026 EUR 1
Pagamento
Mandato SDD
Banca d'appoggio
Scadenze di Pagamento
30/11/2026 € 31,90
Articolo Descrizione U.M. Qta   Valore   Sconto  Iva   Imponibile
FIB_FIB_MAT_AAB_001
 N° ordine 199732657 Fibra Aruba All-in Aree Bianche  da
17/11/2026 a 17/12/2026 PZ 1 € 22,87 € 0,00 V3 € 22,87
FIB_FIB_MAT_IPV_001 N° ordine 199732657 Indirizzo IPv4 statico  da
17/11/2026 a 17/12/2026 PZ 1 € 3,28 € 0,00 V3 € 3,28
FIB_FIB_MAT_FZ8_001 N° ordine 199732657 Opzione 2500/1000 Mbps CD  da
17/11/2026 a 17/12/2026 PZ 1 € 3,28 € 0,00 V3 € 3,28
FIB_SCO_MAT_SCO_001 N° ordine 199732657 Sconto PZ 1 € -3,28 € 0,00 V3 € -3,28
Mese Traffico: 10/2026
Numero Chiamate: 0
Durata Totale: 00:00:00
V3 Iva vendite 22% 22% € 26,15 € 5,75 € 31,90
TOTALE FATTURA
Imponibile € 26,15
Imposta € 5,75
Totale € 31,90
Totale da Pagare € 31,90
Note Aggiuntive:
FATTURA GIA' PAGATA
"""


def test_parse():
    f = aruba.parse_text(TESTO)
    assert f["numero"] == "1000261000564845"
    assert f["data"] == "2026-11-30"
    assert f["importo_totale"] == 31.90
    assert f["imponibile"] == 26.15 and f["imposta"] == 5.75
    assert f["pagamento"] == "Mandato SDD"
    assert f["pagata"] is True
    assert (f["periodo_da"], f["periodo_a"]) == ("2026-11-17", "2026-12-17")
    assert f["servizio"] == "Fibra Aruba All-in Aree Bianche"
    assert len(f["voci"]) == 4 and f["voci"][3]["valore"] == -3.28
    assert round(sum(v["imponibile"] for v in f["voci"]), 2) == f["imponibile"]
    assert f["numero_chiamate"] == 0


def test_non_pagata_e_migliaia():
    t = TESTO.replace("FATTURA GIA' PAGATA", "").replace("Totale € 31,90", "Totale € 1.031,90")
    f = aruba.parse_text(t)
    assert f["pagata"] is False
    assert f["importo_totale"] == 1031.90


def test_riepilogo():
    base = aruba.parse_text(TESTO)
    fatture = {}
    for i, (d, imp, pag) in enumerate(
        [("2025-12-31", 31.90, True), ("2026-10-31", 31.90, True), ("2026-11-30", 35.00, False)]
    ):
        fatture[str(i)] = {**base, "numero": str(i), "data": d, "importo_totale": imp,
                           "pagata": pag, "scadenza": "2026-12-20" if not pag else d}
    r = riepilogo(fatture, date(2026, 12, 11))
    assert r["ultima"]["data"] == "2026-11-30"
    assert r["spesa_anno"] == 66.90
    assert r["mesi_anno"] == {"Ott": 31.90, "Nov": 35.00}
    assert r["da_pagare"] == 35.00 and r["non_pagate"] == 1
    assert r["prossima_scadenza"] == "2026-12-20"
    assert r["media_mensile"] == round((31.90 + 31.90 + 35.00) / 3, 2)
    assert periodo_label("2026-11-17", "2026-12-17") == "Nov - Dic 2026"
    assert periodo_label("2025-12-17", "2026-01-17") == "Dic 2025 - Gen 2026"


def test_prossimo_addebito():
    from summary import prossimo_addebito
    f = {"periodo_a": "2026-12-17"}
    assert prossimo_addebito(f, date(2026, 12, 11)) == "2026-12-17"
    assert prossimo_addebito(f, date(2027, 1, 20)) == "2027-02-17"
    assert prossimo_addebito({"periodo_a": "2027-01-31"}, date(2027, 2, 5)) == "2027-02-28"


def test_pec_esclusa_dai_sensori_fibra():
    base = aruba.parse_text(TESTO)
    pec = {**base, "numero": "pec", "data": "2026-12-07", "importo_totale": 12.08,
           "fibra": False, "servizio": "Casella Standard", "periodo_da": "2026-12-07",
           "periodo_a": "2027-12-07"}
    r = riepilogo({"f": base, "pec": pec}, date(2026, 12, 11))
    assert r["ultima"]["numero"] == base["numero"]
    assert r["spesa_anno"] == 31.90 and r["altri_servizi_anno"] == 12.08
    assert r["prossimo_addebito"] == "2026-12-17"
    assert len(r["lista"]) == 2 and r["fatture_altri_servizi"] == 1


def test_fattura_mista_fibra_pec():
    from summary import importo_fibra
    base = aruba.parse_text(TESTO)
    pec_voce = {"codice": "PEC_STD_001", "ordine": "1", "descrizione": "Casella Standard",
                "da": None, "a": None, "quantita": 1, "valore": 9.90, "sconto": 0.0,
                "imponibile": 9.90}
    mista = {**base, "voci": base["voci"] + [pec_voce], "importo_totale": 31.90 + 12.08}
    assert importo_fibra(base) == 31.90
    assert importo_fibra(mista) == 31.90
    r = riepilogo({"m": mista}, date(2026, 12, 11))
    assert r["spesa_anno"] == 31.90 and r["altri_servizi_anno"] == 12.08

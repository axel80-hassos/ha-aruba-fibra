# Aruba Fibra per Home Assistant

> ⚠️ **Integrazione non ufficiale**: non è affiliata né supportata da Aruba S.p.A.

Archivio delle fatture **Aruba.it** in Home Assistant, letto dalle mail.

Ogni mese Aruba manda la mail "La tua fattura per gli ordini di Aruba" con la fattura in PDF.
L'integrazione legge la casella via IMAP, scarica il PDF, lo interpreta e ne tiene
l'archivio. Non entra nell'area clienti Aruba, quindi non si rompe se Aruba cambia il sito.

## Cosa ottieni

| Entità | Contenuto |
|---|---|
| `sensor.aruba_fibra_ultima_fattura` | Importo dell'ultima fattura. Attributi: numero, data, periodo, voci, pagamento, chiamate |
| `sensor.aruba_fibra_spesa_anno_corrente` | Totale dell'anno, con il dettaglio per mese |
| `sensor.aruba_fibra_costo_medio_mensile` | Media delle fatture degli ultimi 12 mesi |
| `sensor.aruba_fibra_importo_da_pagare` | Somma delle fatture senza la dicitura "FATTURA GIÀ PAGATA" |
| `sensor.aruba_fibra_fatture_non_pagate` | Quante sono |
| `sensor.aruba_fibra_prossimo_addebito` | Data del prossimo prelievo SDD (fine del periodo dell'ultima fattura) |
| `sensor.aruba_fibra_prossima_scadenza` | Prima scadenza non pagata (vuoto con addebito SDD) |
| `sensor.aruba_fibra_offerta` | Servizio principale e voci dell'ultima fattura |
| `sensor.aruba_fibra_dettagli_fatture` | Numero di fatture. Attributi `fattura_1…N` per i grafici |
| `sensor.aruba_fibra_ultimo_controllo` | Ultima lettura della posta ed eventuale errore |
| `button.aruba_fibra_controlla_fatture` | Legge subito la posta |
| servizio `aruba_fibra.rescan` | Rilegge tutte le mail da capo |

C'è anche la card **`custom:aruba-invoice-card`**: elenca le fatture e apre il PDF con un tocco.
Viene caricata dall'integrazione, quindi non va aggiunta tra le risorse.

## Fibra e altri servizi Aruba

Aruba manda un'unica fattura per tutti i servizi (Fibra, PEC, domini, hosting...).
I sensori `aruba_fibra_*` contano **solo la Fibra**: nelle fatture miste prendono le voci `FIB_*` più IVA.
Le fatture degli altri servizi restano in archivio e nella card, con il nome del servizio;
la loro spesa dell'anno è nell'attributo `altri_servizi_aruba` di `sensor.aruba_fibra_spesa_anno_corrente`.

## Privacy

- I PDF sono salvati in `/config/aruba_fibra/`, **non** in `/config/www` (che è pubblica).
  Si scaricano solo da utenti autenticati, con link firmati che scadono dopo 2 minuti.
- Il parser non estrae indirizzo, codice fiscale né IBAN.
- La casella viene aperta in sola lettura: le mail non vengono segnate come lette.

## Installazione (HACS)

1. HACS → ⋮ → **Repository personalizzati** → `https://github.com/axel80-hassos/ha-aruba-fibra`, tipo **Integrazione**.
2. Cerca **Aruba Fibra**, scarica, riavvia Home Assistant.
3. **Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Aruba Fibra**.

### Gmail

Gmail accetta IMAP solo con una **password per le app**:
Account Google → Sicurezza → Verifica in due passaggi (attiva) → **Password per le app**.
Crea una password chiamata "Home Assistant" e usala al posto della tua password.

- Server: `imap.gmail.com`, porta `993`
- Cartella: `INBOX`. Se archivi le mail, usa `[Gmail]/Tutti i messaggi`
  (`[Gmail]/All Mail` con Gmail in inglese).

Al primo avvio vengono lette **tutte** le fatture Aruba presenti nella casella.

## Dopo l'installazione

Le modifiche alla plancia sono in [`dashboard/plancia_spese_aruba.yaml`](dashboard/plancia_spese_aruba.yaml).

Se una fattura non viene interpretata, il PDF finisce comunque in
`/config/aruba_fibra/non_letta_*.pdf` e nel log c'è un avviso.

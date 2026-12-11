/* Aruba Fibra – storico fatture con apertura del PDF.
 * type: custom:aruba-invoice-card
 * entity: sensor.aruba_fibra_dettagli_fatture   (facoltativo)
 * title: Storico fatture Aruba                  (facoltativo)
 * max: 12                                       (righe mostrate prima di "Mostra tutte")
 */
const ARUBA_CARD_VERSION = "1.2.0";

class ArubaInvoiceCard extends HTMLElement {
  setConfig(config) {
    this._config = {
      entity: "sensor.aruba_fibra_dettagli_fatture",
      title: "Storico fatture Aruba",
      max: 12,
      ...config,
    };
    this._all = false;
    this._lastState = undefined;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config.entity];
    if (st !== this._lastState) {
      this._lastState = st;
      this._render();
    }
  }

  getCardSize() {
    return 2 + Math.min(this._rows().length, this._config.max);
  }

  static getStubConfig() {
    return { title: "Storico fatture Aruba" };
  }

  _rows() {
    const st = this._lastState;
    if (!st) return [];
    return Object.keys(st.attributes)
      .filter((k) => /^fattura_\d+$/.test(k))
      .map((k) => st.attributes[k])
      .filter(Boolean)
      .sort((a, b) => (b.data || "").localeCompare(a.data || ""));
  }

  static _date(iso) {
    if (!iso) return "—";
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }

  static _eur(v) {
    return v == null
      ? "—"
      : Number(v).toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
  }

  static _esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  async _open(numero, btn) {
    if (!this._hass) return;
    btn.disabled = true;
    // Apri subito la finestra (i browser bloccano i popup aperti dopo un await).
    const win = window.open("", "_blank");
    try {
      const res = await this._hass.callWS({
        type: "auth/sign_path",
        path: `/api/aruba_fibra/pdf/${encodeURIComponent(numero)}`,
        expires: 120,
      });
      const url = this._hass.hassUrl ? this._hass.hassUrl(res.path) : new URL(res.path, location.origin).href;
      if (win) win.location.href = url;
      else window.location.href = url;
    } catch (err) {
      if (win) win.close();
      alert(`PDF non disponibile: ${err.message || err}`);
    } finally {
      btn.disabled = false;
    }
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const E = ArubaInvoiceCard;
    const rows = this._rows();
    const shown = this._all ? rows : rows.slice(0, this._config.max);
    const body = rows.length
      ? shown
          .map(
            (f) => `
        <tr>
          <td>${E._date(f.data)}</td>
          <td class="per">${E._esc(f.periodo || "")}${
            f.fibra === false && f.servizio ? `<div class="srv">${E._esc(f.servizio)}</div>` : ""
          }</td>
          <td class="num">${E._eur(f.importo_totale)}</td>
          <td class="st">${f.pagata ? '<span class="ok">Pagata</span>' : '<span class="ko">Da pagare</span>'}</td>
          <td class="pdf">${
            f.file
              ? `<button data-n="${E._esc(f.numero)}" title="Apri PDF n. ${E._esc(f.numero)}"><ha-icon icon="mdi:file-pdf-box"></ha-icon></button>`
              : ""
          }</td>
        </tr>`
          )
          .join("")
      : `<tr><td colspan="5" class="empty">${
          this._lastState ? "Nessuna fattura trovata nella posta" : `Entità ${E._esc(this._config.entity)} non trovata`
        }</td></tr>`;

    const more =
      rows.length > this._config.max
        ? `<div class="more"><button id="more">${this._all ? "Mostra meno" : `Mostra tutte (${rows.length})`}</button></div>`
        : "";

    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 12px 16px 8px; }
        .title { font-size: 1.15em; font-weight: 500; margin-bottom: 6px; display:flex; gap:8px; align-items:center; }
        table { width: 100%; border-collapse: collapse; font-size: 0.95em; }
        th { text-align: left; font-weight: 500; color: var(--secondary-text-color); padding: 4px 4px; font-size: 0.85em; }
        td { padding: 6px 4px; border-top: 1px solid var(--divider-color); }
        .num, th.num { text-align: right; white-space: nowrap; }
        .per { color: var(--secondary-text-color); }
        .srv { font-size: 0.8em; color: var(--primary-color); }
        .st { text-align: center; }
        .ok { color: var(--success-color, #43a047); }
        .ko { color: var(--warning-color, #ffa000); font-weight: 600; }
        .pdf { text-align: right; width: 36px; }
        .pdf button { background: none; border: none; cursor: pointer; color: var(--primary-color); padding: 2px; }
        .pdf button[disabled] { opacity: .4; }
        .empty { text-align: center; color: var(--secondary-text-color); padding: 16px; }
        .more { text-align: center; padding-top: 6px; }
        .more button { background: none; border: none; color: var(--primary-color); cursor: pointer; font: inherit; }
      </style>
      <ha-card>
        <div class="title"><ha-icon icon="mdi:file-document-multiple-outline"></ha-icon>${E._esc(this._config.title)}</div>
        <table>
          <thead><tr><th>Data</th><th>Periodo</th><th class="num">Importo</th><th style="text-align:center">Stato</th><th></th></tr></thead>
          <tbody>${body}</tbody>
        </table>
        ${more}
      </ha-card>`;

    this.shadowRoot.querySelectorAll(".pdf button").forEach((b) =>
      b.addEventListener("click", () => this._open(b.dataset.n, b))
    );
    const m = this.shadowRoot.getElementById("more");
    if (m) m.addEventListener("click", () => { this._all = !this._all; this._render(); });
  }
}

if (!customElements.get("aruba-invoice-card")) {
  customElements.define("aruba-invoice-card", ArubaInvoiceCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "aruba-invoice-card",
    name: "Aruba – storico fatture",
    description: "Elenco delle fatture Aruba con apertura del PDF",
  });
  console.info(`%c ARUBA-INVOICE-CARD %c ${ARUBA_CARD_VERSION} `, "background:#e65100;color:#fff", "");
}

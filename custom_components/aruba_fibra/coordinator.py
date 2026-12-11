"""Coordinator: scarica le nuove fatture e tiene l'archivio locale."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import logging
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FOLDER,
    CONF_PORT,
    CONF_SCAN_HOURS,
    CONF_SENDER,
    CONF_SERVER,
    DEFAULT_FOLDER,
    DEFAULT_PORT,
    DEFAULT_SCAN_HOURS,
    DEFAULT_SENDER,
    DEFAULT_SERVER,
    DOMAIN,
    PDF_DIR,
    STORAGE_VERSION,
    SUBJECT_KEYWORD,
)
from .mail_client import MailAuthError, MailConnectError, fetch_invoices
from .parser import parse_pdf
from .summary import riepilogo

_LOGGER = logging.getLogger(__name__)


class ArubaFibraCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Tiene in memoria e su disco le fatture lette dalle mail."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        hours = entry.options.get(CONF_SCAN_HOURS, DEFAULT_SCAN_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=hours),
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.invoices: dict[str, dict[str, Any]] = {}
        self.seen: set[str] = set()
        self.pdf_dir = Path(hass.config.path(PDF_DIR))
        self.last_error: str | None = None
        self.last_check: str | None = None

    async def async_load(self) -> None:
        """Carica l'archivio salvato."""
        stored = await self._store.async_load() or {}
        self.invoices = stored.get("invoices", {})
        self.seen = set(stored.get("seen", []))

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"invoices": self.invoices, "seen": sorted(self.seen)}
        )

    async def async_rescan(self) -> None:
        """Dimentica le mail già lette e riscarica tutto."""
        self.seen.clear()
        await self.async_refresh()

    def _opt(self, key: str, default: Any) -> Any:
        entry = self.config_entry
        return entry.options.get(key, entry.data.get(key, default))

    def _save_pdf(self, name: str, data: bytes) -> None:
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        (self.pdf_dir / name).write_bytes(data)

    async def _async_update_data(self) -> dict[str, Any]:
        entry = self.config_entry
        try:
            mails = await self.hass.async_add_executor_job(
                fetch_invoices,
                self._opt(CONF_SERVER, DEFAULT_SERVER),
                int(self._opt(CONF_PORT, DEFAULT_PORT)),
                entry.data[CONF_USERNAME],
                entry.data[CONF_PASSWORD],
                self._opt(CONF_FOLDER, DEFAULT_FOLDER),
                self._opt(CONF_SENDER, DEFAULT_SENDER),
                SUBJECT_KEYWORD,
                set(self.seen),
            )
        except MailAuthError as err:
            raise ConfigEntryAuthFailed(f"Login IMAP rifiutato: {err}") from err
        except MailConnectError as err:
            # Le fatture già salvate restano visibili anche se la mail non risponde.
            self.last_error = str(err)
            _LOGGER.warning("Aruba Fibra: %s", err)
            return self._build()

        nuove = 0
        for mail in mails:
            for filename, data in mail.pdfs:
                try:
                    fattura = await self.hass.async_add_executor_job(parse_pdf, data)
                except Exception as err:  # noqa: BLE001 - un PDF strano non deve bloccare gli altri
                    nome = "non_letta_" + hashlib.sha1(data).hexdigest()[:10] + ".pdf"
                    await self.hass.async_add_executor_job(self._save_pdf, nome, data)
                    _LOGGER.warning(
                        "Fattura '%s' (%s) non interpretata: %s. PDF salvato come %s",
                        mail.subject, filename, err, nome,
                    )
                    continue
                await self.hass.async_add_executor_job(
                    self._save_pdf, f"{fattura['numero']}.pdf", data
                )
                fattura["file"] = f"{fattura['numero']}.pdf"
                fattura["ricevuta"] = mail.date
                if fattura["numero"] not in self.invoices:
                    nuove += 1
                self.invoices[fattura["numero"]] = fattura
            self.seen.add(mail.message_id)

        if mails:
            await self._async_save()
        if nuove:
            _LOGGER.info("Aruba Fibra: %d nuove fatture", nuove)
        self.last_error = None
        self.last_check = dt_util.now().isoformat()
        return self._build()

    def _build(self) -> dict[str, Any]:
        return riepilogo(self.invoices, dt_util.now().date())

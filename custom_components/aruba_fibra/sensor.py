"""Sensori Aruba Fibra."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import CURRENCY_EURO, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ArubaConfigEntry
from .const import DOMAIN, MAX_ATTR_INVOICES, NAME
from .coordinator import ArubaFibraCoordinator
from .summary import importo_fibra, periodo_label

Data = dict[str, Any]


def _voce_breve(v: dict[str, Any]) -> dict[str, Any]:
    return {"descrizione": v["descrizione"], "imponibile": v["imponibile"]}


def _fattura_attr(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "numero": f["numero"],
        "data": f.get("data"),
        "importo_totale": f["importo_totale"],
        "importo_fibra": importo_fibra(f) if f.get("voci") else None,
        "imponibile": f.get("imponibile"),
        "imposta": f.get("imposta"),
        "periodo_da": f.get("periodo_da"),
        "periodo_a": f.get("periodo_a"),
        "periodo": periodo_label(f.get("periodo_da"), f.get("periodo_a")),
        "scadenza": f.get("scadenza"),
        "pagamento": f.get("pagamento"),
        "pagata": f.get("pagata"),
        "servizio": f.get("servizio"),
        "fibra": f.get("fibra"),
        "file": f.get("file"),
    }


def _ultima_attrs(d: Data, c: ArubaFibraCoordinator) -> dict[str, Any]:
    f = d["ultima"]
    if not f:
        return {}
    return {
        **_fattura_attr(f),
        "voci": [_voce_breve(v) for v in f.get("voci", [])],
        "mese_traffico": f.get("mese_traffico"),
        "numero_chiamate": f.get("numero_chiamate"),
        "durata_chiamate": f.get("durata_chiamate"),
    }


def _dettagli_attrs(d: Data, c: ArubaFibraCoordinator) -> dict[str, Any]:
    return {
        f"fattura_{i}": _fattura_attr(f)
        for i, f in enumerate(d["lista"][:MAX_ATTR_INVOICES], start=1)
    }


def _offerta_attrs(d: Data, c: ArubaFibraCoordinator) -> dict[str, Any]:
    f = d["ultima"]
    if not f:
        return {}
    return {
        "canone_mensile": importo_fibra(f),
        "pagamento": f.get("pagamento"),
        "voci": [_voce_breve(v) for v in f.get("voci", [])],
    }


def _iso_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@dataclass(frozen=True, kw_only=True)
class ArubaSensorDescription(SensorEntityDescription):
    """Descrizione di un sensore."""

    value_fn: Callable[[Data, ArubaFibraCoordinator], Any]
    attrs_fn: Callable[[Data, ArubaFibraCoordinator], dict[str, Any]] | None = None


EURO = {"device_class": SensorDeviceClass.MONETARY, "native_unit_of_measurement": CURRENCY_EURO}

SENSORS: tuple[ArubaSensorDescription, ...] = (
    ArubaSensorDescription(
        key="ultima_fattura",
        translation_key="ultima_fattura",
        icon="mdi:file-document-outline",
        suggested_display_precision=2,
        value_fn=lambda d, c: importo_fibra(d["ultima"]) if d["ultima"] else None,
        attrs_fn=_ultima_attrs,
        **EURO,
    ),
    ArubaSensorDescription(
        key="importo_da_pagare",
        translation_key="importo_da_pagare",
        icon="mdi:cash-clock",
        suggested_display_precision=2,
        value_fn=lambda d, c: d["da_pagare"],
        **EURO,
    ),
    ArubaSensorDescription(
        key="fatture_non_pagate",
        translation_key="fatture_non_pagate",
        icon="mdi:file-alert-outline",
        value_fn=lambda d, c: d["non_pagate"],
    ),
    ArubaSensorDescription(
        key="prossima_scadenza",
        translation_key="prossima_scadenza",
        icon="mdi:calendar-alert",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d, c: _iso_date(d["prossima_scadenza"]),
    ),
    ArubaSensorDescription(
        key="prossimo_addebito",
        translation_key="prossimo_addebito",
        icon="mdi:bank-transfer-out",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d, c: _iso_date(d["prossimo_addebito"]),
        attrs_fn=lambda d, c: {
            "importo_previsto": importo_fibra(d["ultima"]) if d["ultima"] else None,
            "pagamento": (d["ultima"] or {}).get("pagamento"),
        },
    ),
    ArubaSensorDescription(
        key="spesa_anno_corrente",
        translation_key="spesa_anno_corrente",
        icon="mdi:sigma",
        suggested_display_precision=2,
        value_fn=lambda d, c: d["spesa_anno"],
        attrs_fn=lambda d, c: {
            "mesi": d["mesi_anno"],
            "fatture": d["fatture_anno"],
            "altri_servizi_aruba": d["altri_servizi_anno"],
        },
        **EURO,
    ),
    ArubaSensorDescription(
        key="costo_medio_mensile",
        translation_key="costo_medio_mensile",
        icon="mdi:chart-bell-curve",
        suggested_display_precision=2,
        value_fn=lambda d, c: d["media_mensile"],
        **EURO,
    ),
    ArubaSensorDescription(
        key="offerta",
        translation_key="offerta",
        icon="mdi:file-sign",
        value_fn=lambda d, c: (d["ultima"] or {}).get("servizio"),
        attrs_fn=_offerta_attrs,
    ),
    ArubaSensorDescription(
        key="dettagli_fatture",
        translation_key="dettagli_fatture",
        icon="mdi:file-document-multiple-outline",
        value_fn=lambda d, c: len(d["lista"]),
        attrs_fn=lambda d, c: {
            "fatture_altri_servizi": d["fatture_altri_servizi"],
            **_dettagli_attrs(d, c),
        },
    ),
    ArubaSensorDescription(
        key="ultimo_controllo",
        translation_key="ultimo_controllo",
        icon="mdi:email-sync-outline",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d, c: _ts(c.last_check),
        attrs_fn=lambda d, c: {"errore": c.last_error, "totale_fatturato": d["totale"]},
    ),
)


def device_info(entry_id: str) -> DeviceInfo:
    """Dispositivo 'Aruba Fibra' che raggruppa le entità."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=NAME,
        manufacturer="Aruba S.p.A.",
        model="Fatture via email",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://customerarea.aruba.it",
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ArubaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crea i sensori."""
    coordinator = entry.runtime_data
    async_add_entities(
        (ArubaDettagliSensor if desc.key == "dettagli_fatture" else ArubaSensor)(coordinator, desc)
        for desc in SENSORS
    )


class ArubaSensor(CoordinatorEntity[ArubaFibraCoordinator], SensorEntity):
    """Sensore calcolato dalle fatture salvate."""

    _attr_has_entity_name = True
    entity_description: ArubaSensorDescription

    def __init__(self, coordinator: ArubaFibraCoordinator, desc: ArubaSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = desc
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{desc.key}"
        self._attr_device_info = device_info(entry_id)
        # entity_id stabili e in italiano, come quelli usati nella plancia
        self.entity_id = f"sensor.aruba_fibra_{desc.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        return fn(self.coordinator.data, self.coordinator) if fn else None


class ArubaDettagliSensor(ArubaSensor):
    """Elenco fatture: gli attributi non finiscono nello storico (recorder)."""

    _unrecorded_attributes = frozenset(
        f"fattura_{i}" for i in range(1, MAX_ATTR_INVOICES + 1)
    )

"""Configurazione da interfaccia: casella di posta che riceve le fatture Aruba."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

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
    NAME,
)
from .mail_client import MailAuthError, MailConnectError, check_login

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL))


def _user_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): EMAIL,
            vol.Required(CONF_PASSWORD): PASSWORD,
            vol.Required(CONF_SERVER, default=defaults.get(CONF_SERVER, DEFAULT_SERVER)): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.Coerce(int),
            vol.Required(CONF_FOLDER, default=defaults.get(CONF_FOLDER, DEFAULT_FOLDER)): str,
            vol.Required(CONF_SENDER, default=defaults.get(CONF_SENDER, DEFAULT_SENDER)): str,
        }
    )


async def _validate(hass, data: Mapping[str, Any]) -> dict[str, str]:
    try:
        await hass.async_add_executor_job(
            check_login,
            data[CONF_SERVER],
            int(data[CONF_PORT]),
            data[CONF_USERNAME],
            data[CONF_PASSWORD],
            data[CONF_FOLDER],
        )
    except MailAuthError:
        return {"base": "invalid_auth"}
    except MailConnectError:
        return {"base": "cannot_connect"}
    return {}


class ArubaFibraConfigFlow(ConfigFlow, domain=DOMAIN):
    """Flusso di configurazione."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].lower())
            self._abort_if_unique_id_configured()
            errors = await _validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(title=NAME, data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            errors = await _validate(self.hass, data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            description_placeholders={"username": entry.data[CONF_USERNAME]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ArubaFibraOptionsFlow()


class ArubaFibraOptionsFlow(OptionsFlow):
    """Opzioni: cartella, mittente, frequenza."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        cur = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_FOLDER, default=cur.get(CONF_FOLDER, DEFAULT_FOLDER)): str,
                    vol.Required(CONF_SENDER, default=cur.get(CONF_SENDER, DEFAULT_SENDER)): str,
                    vol.Required(
                        CONF_SCAN_HOURS, default=cur.get(CONF_SCAN_HOURS, DEFAULT_SCAN_HOURS)
                    ): NumberSelector(
                        NumberSelectorConfig(min=1, max=48, step=1, mode=NumberSelectorMode.BOX)
                    ),
                }
            ),
        )

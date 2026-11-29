"""Config and options flow."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector, SelectSelectorConfig, TextSelector, TextSelectorConfig, TextSelectorType,
)

from .api import (
    TuyaAuthError, TuyaError, TuyaExpiredError, TuyaMapApi, TuyaPermissionError,
)
from .const import (
    CONF_ACCESS_ID, CONF_ACCESS_SECRET, CONF_DEVICE_ID, CONF_REGION,
    CONF_ROOM_NAMES, CONF_SHOW_PATH, DOMAIN, REGIONS,
)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class CongaMapConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, data: Mapping[str, Any]) -> str | None:
        api = TuyaMapApi(
            async_get_clientsession(self.hass), REGIONS[data[CONF_REGION]],
            data[CONF_ACCESS_ID], data[CONF_ACCESS_SECRET], data[CONF_DEVICE_ID],
        )
        try:
            record = await api.latest_record()
        except TuyaAuthError:
            return "invalid_auth"
        except TuyaExpiredError:
            return "expired"
        except TuyaPermissionError:
            return "no_permission"
        except TuyaError:
            return "cannot_connect"
        return None if record else "no_map"

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            data = {k: v.strip() for k, v in user_input.items()}
            await self.async_set_unique_id(data[CONF_DEVICE_ID])
            self._abort_if_unique_id_configured()
            if error := await self._check(data):
                errors["base"] = error
            else:
                return self.async_create_entry(title="Conga Map", data=data)
        schema = vol.Schema({
            vol.Required(CONF_ACCESS_ID): str,
            vol.Required(CONF_ACCESS_SECRET): SECRET,
            vol.Required(CONF_DEVICE_ID): str,
            vol.Required(CONF_REGION, default="eu"): SelectSelector(
                SelectSelectorConfig(options=list(REGIONS), translation_key="region")
            ),
        })
        if user_input is not None:
            schema = self.add_suggested_values_to_schema(
                schema, {k: v for k, v in user_input.items() if k != CONF_ACCESS_SECRET}
            )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            updates = {k: v.strip() for k, v in user_input.items()}
            if error := await self._check({**entry.data, **updates}):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry, data_updates=updates)
        return self.async_show_form(
            step_id="reauth_confirm", errors=errors,
            data_schema=vol.Schema({
                vol.Required(CONF_ACCESS_ID, default=entry.data[CONF_ACCESS_ID]): str,
                vol.Required(CONF_ACCESS_SECRET): SECRET,
            }),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return CongaMapOptionsFlow()


class CongaMapOptionsFlow(OptionsFlow):
    """Room names (one field per room found in the map) and path visibility."""

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        options = self.config_entry.options
        saved = dict(options.get(CONF_ROOM_NAMES, {}))
        coordinator = getattr(self.config_entry, "runtime_data", None)
        shown = coordinator.data.rooms if coordinator and coordinator.data else {}
        fields = {f"Room{i}": str(i) for i in sorted(shown)}
        if user_input is not None:
            for field, room in fields.items():
                name = user_input.get(field, "").strip()
                if name and name != field:
                    saved[room] = name
                else:
                    saved.pop(room, None)
            return self.async_create_entry(data={
                CONF_SHOW_PATH: user_input[CONF_SHOW_PATH], CONF_ROOM_NAMES: saved,
            })
        schema = {
            vol.Required(CONF_SHOW_PATH, default=options.get(CONF_SHOW_PATH, True)): bool
        }
        for field, room in fields.items():
            schema[vol.Optional(
                field, description={"suggested_value": saved.get(room, "")}
            )] = str
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))

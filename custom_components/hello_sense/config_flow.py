"""Setting up a Sense, and confirming the pills it relays."""

import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, ConfigSubentryFlow, SubentryFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig

from .const import (
    ALARM,
    CONF_AES_KEY,
    CONF_CERTIFICATE,
    CONF_CLOCK_PORT,
    CONF_PILL_ID,
    CONF_PRIVATE_KEY,
    CONF_TLS_PORT,
    DEFAULT_CLOCK_PORT,
    DEFAULT_TLS_PORT,
    DOMAIN,
)
from .edge.tls import TlsCredentials, credentials_problem

_KEY = re.compile(r"^[0-9a-f]{32}$")
_PEM = TextSelector(TextSelectorConfig(multiline=True))
_SETUP_GUIDE_URL = "https://github.com/nlochschmidt/hello-sense/blob/main/sense/SENSE_SETUP.md"


def pill_name(pill_id: str) -> str:
    return f"Pill {pill_id[-4:]}"


class HelloSenseConfigFlow(ConfigFlow, domain=DOMAIN):
    # Version 2: alarms are subentries instead of two fixed slots.
    VERSION = 2

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        return {} if CONF_PILL_ID in config_entry.data else {ALARM: AlarmFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_AES_KEY].strip().lower()
            credentials = TlsCredentials(user_input[CONF_CERTIFICATE], user_input[CONF_PRIVATE_KEY])
            if not _KEY.match(key):
                errors[CONF_AES_KEY] = "invalid_key"
            elif problem := await self.hass.async_add_executor_job(credentials_problem, credentials):
                errors[problem] = "invalid_certificate" if problem == CONF_CERTIFICATE else "invalid_private_key"
            else:
                await self.async_set_unique_id(key)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Hello Sense", data={**user_input, CONF_AES_KEY: key})

        schema = vol.Schema(
            {
                vol.Required(CONF_AES_KEY): str,
                vol.Required(CONF_CERTIFICATE): _PEM,
                vol.Required(CONF_PRIVATE_KEY): _PEM,
                vol.Required(CONF_TLS_PORT, default=DEFAULT_TLS_PORT): int,
                vol.Required(CONF_CLOCK_PORT, default=DEFAULT_CLOCK_PORT): int,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
            description_placeholders={"setup_guide_url": _SETUP_GUIDE_URL},
        )

    async def async_step_pill(self, discovery: dict[str, Any]) -> ConfigFlowResult:
        """A pill the Sense relayed for the first time."""
        pill_id = discovery[CONF_PILL_ID]
        await self.async_set_unique_id(pill_id)
        self._abort_if_unique_id_configured()
        self._pill_id = pill_id
        self.context["title_placeholders"] = {"name": pill_name(pill_id)}
        return await self.async_step_confirm_pill()

    async def async_step_confirm_pill(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=pill_name(self._pill_id), data={CONF_PILL_ID: self._pill_id})
        return self.async_show_form(step_id="confirm_pill", description_placeholders={"name": pill_name(self._pill_id)})


class AlarmFlow(ConfigSubentryFlow):
    """Adding an alarm. Everything but its name is set on the alarm's device."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=user_input[CONF_NAME], data={})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({vol.Required(CONF_NAME, default="Alarm"): str}))

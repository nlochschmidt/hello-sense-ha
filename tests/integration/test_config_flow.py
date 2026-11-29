import json
import string
from pathlib import Path

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.hello_sense.const import (
    CONF_AES_KEY,
    CONF_CERTIFICATE,
    CONF_CLOCK_PORT,
    CONF_PILL_ID,
    CONF_PRIVATE_KEY,
    CONF_TLS_PORT,
    DOMAIN,
    SOURCE_PILL,
)

KEY_HEX = "00112233445566778899aabbccddeeff"
STRINGS = Path(__file__).parents[2] / "custom_components" / DOMAIN / "strings.json"


def setup_input(tls, key=KEY_HEX, certificate=None):
    return {
        CONF_AES_KEY: key,
        CONF_CERTIFICATE: certificate or tls.certificate_pem,
        CONF_PRIVATE_KEY: tls.private_key_pem,
        CONF_TLS_PORT: 0,
        CONF_CLOCK_PORT: 0,
    }


async def start(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


def placeholders_in_description(step_id):
    description = json.loads(STRINGS.read_text())["config"]["step"][step_id]["description"]
    return {field for _, field, _, _ in string.Formatter().parse(description) if field}


async def test_setup_form_fills_every_placeholder_its_description_uses(hass):
    flow = await start(hass)
    assert placeholders_in_description("user") <= set(flow["description_placeholders"] or {})


async def test_sets_up_a_sense_from_its_key_and_certificate(hass, tls):
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], setup_input(tls))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Hello Sense"
    assert result["data"][CONF_AES_KEY] == KEY_HEX


async def test_refuses_a_key_that_is_not_32_hex_characters(hass, tls):
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], setup_input(tls, key="not-a-key"))
    assert result["errors"] == {CONF_AES_KEY: "invalid_key"}


async def test_refuses_a_certificate_it_cannot_read(hass, tls):
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], setup_input(tls, certificate="garbage"))
    assert result["errors"] == {CONF_CERTIFICATE: "invalid_certificate"}


async def test_offers_a_newly_seen_pill_as_pill_and_its_last_digits(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_PILL}, data={CONF_PILL_ID: "AAAA0000BBBB1111"})
    assert flow["type"] is FlowResultType.FORM
    assert flow["description_placeholders"] == {"name": "Pill 1111"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert (result["type"], result["title"]) == (FlowResultType.CREATE_ENTRY, "Pill 1111")


async def test_offers_each_pill_only_once(hass):
    data = {CONF_PILL_ID: "AAAA0000BBBB1111"}
    first = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_PILL}, data=data)
    await hass.config_entries.flow.async_configure(first["flow_id"], {})
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_PILL}, data=data)
    assert again["type"] is FlowResultType.ABORT

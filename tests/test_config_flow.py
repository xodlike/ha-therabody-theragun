"""Bluetooth discovery and manual setup."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.therabody_theragun.const import CONF_ADDRESS, CONF_NAME, DOMAIN

from .conftest import ADDRESS, NAME, service_info

FLOW = "custom_components.therabody_theragun.config_flow"


def setup_entry():
    return patch("custom_components.therabody_theragun.async_setup_entry", return_value=True)


async def test_bluetooth_discovery_creates_entry(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"

    with setup_entry():
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: NAME}
    assert result["result"].unique_id == ADDRESS


async def test_bluetooth_discovery_rejects_other_models(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info(name="Theragun mini")
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


async def test_user_picks_discovered_gun(hass):
    other = service_info(address="AA:BB:CC:DD:EE:FF", name="Speaker")
    with patch(f"{FLOW}.async_discovered_service_info", return_value=[service_info(), other]):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert list(result["data_schema"].schema[CONF_ADDRESS].container) == [ADDRESS]

    with setup_entry():
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_without_devices_and_duplicate_discovery(hass, entry):
    with patch(f"{FLOW}.async_discovered_service_info", return_value=[service_info()]):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["reason"] == "no_devices_found"

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["reason"] == "already_configured"


async def test_experimental_models_are_discovered(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info(name="Mini Plus")
    )
    assert result["step_id"] == "bluetooth_confirm"
    with setup_entry():
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["title"] == "Theragun Mini Plus"
    assert result["data"] == {CONF_ADDRESS: ADDRESS, CONF_NAME: "Mini Plus"}

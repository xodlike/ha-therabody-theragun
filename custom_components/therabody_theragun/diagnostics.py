"""Diagnostics to help support more Theragun models."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from . import TheragunConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: TheragunConfigEntry
) -> dict[str, Any]:
    device = entry.runtime_data
    status = device.state.status
    heart_rate = device.state.heart_rate
    return {
        "entry": {"data": dict(entry.data), "options": dict(entry.options)},
        "model": asdict(device.model),
        "connected": device.connected,
        "auto_connect": device.auto_connect,
        "resting": device.resting,
        "firmware": device.state.firmware,
        "status": None if status is None else asdict(status),
        "heart_rate": None if heart_rate is None else asdict(heart_rate),
        "last_raw": device.raw,
    }

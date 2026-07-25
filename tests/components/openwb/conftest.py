"""OpenWB test configuration."""

import pytest

from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _enable_custom_integrations(
    enable_custom_integrations: None, hass: HomeAssistant
) -> None:
    """Enable custom integrations for all openwb tests."""

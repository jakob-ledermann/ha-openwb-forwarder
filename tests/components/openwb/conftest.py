"""OpenWB test configuration."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _enable_custom_integrations(
    enable_custom_integrations: None, hass: HomeAssistant
) -> None:
    """Enable custom integrations for all openwb tests."""


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.openwb.async_setup_entry", return_value=True
    ) as mock_setup_entry:
        yield mock_setup_entry

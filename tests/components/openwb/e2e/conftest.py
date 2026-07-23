"""Shared fixtures for OpenWB E2E tests."""

from paho.mqtt import client as mqtt
import pytest


@pytest.fixture
def mqtt_client():
    """Create a real MQTT client for publishing test messages."""
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="test_publisher",
    )
    yield client
    if client.is_connected():
        client.disconnect()

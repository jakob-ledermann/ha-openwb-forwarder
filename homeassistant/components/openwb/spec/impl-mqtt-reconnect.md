# Implementation Plan: Automatic Reconnection (r[mqtt.reconnect])

## Requirement

r[mqtt.reconnect] The integration MUST automatically reconnect on MQTT disconnection.

> **Why:** MQTT connections can drop due to network issues, wallbox restarts, or broker overloads. Without automatic reconnection, the integration would permanently stop forwarding data until manually reloaded — a poor user experience for a system that should be resilient.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_hub.py - Add test for automatic reconnection:

# r[verify mqtt.reconnect]
async def test_automatic_reconnection_on_disconnect(hass: HomeAssistant) -> None:
    """Property: When the MQTT connection is lost, the Hub MUST automatically.

    attempt to reconnect without manual intervention.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)
    
    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client
    
    # Simulate disconnect
    hub._on_disconnect(mock_client, None, None, None, None)
    
    # Verify that reconnect is attempted
    # paho-mqtt's loop_start() handles reconnection automatically
    # But we need to verify the client is still active
    assert hub._client is not None  # Client should NOT be set to None
    mock_client.loop_start.assert_called()  # Loop should be running
```

### Step 2: Analyze Current Behavior

Looking at the current implementation in `hub.py`:

```python
@callback
def _on_disconnect(
    self,
    client: mqtt.Client,
    userdata: None,
    disconnect_flags: mqtt.DisconnectFlags,
    reason_code: mqtt.ReasonCode,
    properties: mqtt.Properties | None,
) -> None:
    """Handle MQTT disconnect."""
    _LOGGER.warning("Disconnected from MQTT broker: %s", reason_code)
```

The current implementation only logs a warning. It does NOT:
1. Set `self._client = None`
2. Call `client.reconnect()`
3. Schedule a reconnection attempt

However, paho-mqtt's `loop_start()` runs a background thread that handles reconnection automatically when using `loop_start()`. The `on_disconnect` callback is called when the connection is lost, but paho-mqtt will attempt to reconnect automatically if `loop_start()` is running.

### Step 3: Implement

The implementation depends on whether paho-mqtt handles reconnection automatically:

**Option A: If paho-mqtt handles reconnection automatically (current behavior)**
- The test should verify that `loop_start()` was called and the client is not set to None
- No code changes needed

**Option B: If we need explicit reconnection**
- Add explicit reconnection logic in `_on_disconnect`:

```python
@callback
def _on_disconnect(
    self,
    client: mqtt.Client,
    userdata: None,
    disconnect_flags: mqtt.DisconnectFlags,
    reason_code: mqtt.ReasonCode,
    properties: mqtt.Properties | None,
) -> None:
    """Handle MQTT disconnect."""
    _LOGGER.warning("Disconnected from MQTT broker: %s", reason_code)
    
    # Schedule reconnection attempt
    async_call_later(self.hass, 5, self._attempt_reconnect)

@callback
def _attempt_reconnect(self, _now: object) -> None:
    """Attempt to reconnect to MQTT broker."""
    if self._client is None:
        return
    
    try:
        self._client.reconnect()
        _LOGGER.info("Reconnected to MQTT broker")
    except OSError as err:
        _LOGGER.error("Reconnection failed: %s", err)
        # Schedule another attempt with exponential backoff
        async_call_later(self.hass, 30, self._attempt_reconnect)
```

### Step 4: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_hub.py::test_automatic_reconnection_on_disconnect -v
```

### Step 5: Update Existing Test

Update `test_on_disconnect_logs_warning` to verify the reconnect behavior:

```python
# r[verify mqtt.reconnect]
async def test_on_disconnect_logs_warning(hass: HomeAssistant) -> None:
    """Property: For ANY MQTT disconnection event, the Hub MUST log a.

    warning message containing the reason code so that users can
    diagnose connection issues from the HA logs.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)
    
    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client
    
    with patch("homeassistant.components.openwb.hub._LOGGER") as mock_logger:
        hub._on_disconnect(mock_client, None, None, None, None)
        mock_logger.warning.assert_called_once()
        
        # Verify client is still active (reconnection handled by paho-mqtt)
        assert hub._client is not None
```

## Files to Modify

1. `homeassistant/components/openwb/hub.py` - Add reconnection logic if needed
2. `tests/components/openwb/test_hub.py` - Add/update reconnection tests

## Verification

- [ ] Test passes
- [ ] All existing tests still pass
- [ ] Integration automatically reconnects after disconnect
- [ ] No manual intervention required
- [ ] Logs provide visibility into reconnection attempts

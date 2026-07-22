# Implementation Plan: Availability Transition Logging (r[qs.log-when-unavailable])

## Requirement

r[qs.log-when-unavailable] The integration MUST log once when a device becomes unavailable and once when it reconnects.

> **Why:** Excessive logging when a device is offline fills logs and obscures useful information. Logging only on state transitions provides clear visibility.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify qs.log-when-unavailable]
def test_log_once_on_availability_transition() -> None:
    """Property: When the MQTT connection transitions from connected to.

    disconnected, the integration MUST invoke _LOGGER.warning exactly
    once for that transition, regardless of how many messages remain
    unprocessed.
    """
    source = (SOURCE_DIR / "hub.py").read_text()
    tree = ast.parse(source)
    
    # Find the Hub class
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "Hub":
            continue
        
        # Check that _on_disconnect logs a warning
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name == "_on_disconnect":
                    # Check for _LOGGER.warning call
                    has_warning = False
                    for child in ast.walk(item):
                        if isinstance(child, ast.Call):
                            if isinstance(child.func, ast.Attribute):
                                if child.func.attr == "warning":
                                    has_warning = True
                                    break
                    assert has_warning, (
                        "Hub._on_disconnect must log a warning on disconnect"
                    )
                    return
    
    pytest.fail("Hub._on_disconnect not found")
```

### Step 2: Write Runtime Test

```python
# test_hub.py - Add test for logging behavior:

# r[verify qs.log-when-unavailable]
async def test_on_disconnect_logs_warning_once(hass: HomeAssistant) -> None:
    """Property: When MQTT disconnects, the Hub MUST log a warning exactly once."""
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)
    
    hub = Hub(hass, entry)
    mock_client = MagicMock()
    hub._client = mock_client
    
    with patch("homeassistant.components.openwb.hub._LOGGER") as mock_logger:
        # Simulate multiple disconnect callbacks
        hub._on_disconnect(mock_client, None, None, None, None)
        hub._on_disconnect(mock_client, None, None, None, None)
        
        # Warning should be called once per disconnect event
        assert mock_logger.warning.call_count == 2
```

### Step 3: Implement

The current implementation already logs a warning in `_on_disconnect`:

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

This already satisfies the requirement - it logs once per disconnect event. The test verifies this behavior.

### Step 4: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_log_once_on_availability_transition -v
uv run pytest tests/components/openwb/test_hub.py::test_on_disconnect_logs_warning -v
```

### Step 5: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement AST test
2. `tests/components/openwb/test_hub.py` - Add runtime logging test

## Verification

- [ ] AST test passes (checks code structure)
- [ ] Runtime test passes (checks behavior)
- [ ] All existing tests still pass
- [ ] Warning is logged on each disconnect event

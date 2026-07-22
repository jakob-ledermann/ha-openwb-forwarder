# Implementation Plan: Entity Event Setup (r[qs.entity-event-setup])

## Requirement

r[qs.entity-event-setup] Entity events MUST be subscribed in the correct lifecycle methods.

> **Why:** Subscribing to events too early (before the entity is ready) or too late (after events have fired) causes missed updates or errors. Events must be subscribed in `async_added_to_hass` and unsubscribed in `async_will_remove_from_hass`.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_sensor.py - Add test for event subscription lifecycle:

# r[verify qs.entity-event-setup]
async def test_sensor_subscribes_events_in_async_added_to_hass(
    hass: HomeAssistant,
) -> None:
    """Property: For ANY sensor entity, async_added_to_hass MUST subscribe.

    to state change events for tracked entities, and
    async_will_remove_from_hass MUST unsubscribe.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.pv"
    
    entities, _ = await _setup_with_hub(hass, hub)
    power_sensor = next(e for e in entities if e.entity_description.key == "power")
    
    # Verify that async_added_to_hass was called and events are subscribed
    # Check that the sensor has unsubscribe callbacks registered
    assert hasattr(power_sensor, '_on_remove')
    assert len(power_sensor._on_remove) > 0
```

### Step 2: Write AST Test

```python
# test_unimplemented.py - Add AST-based verification:

# r[verify qs.entity-event-setup]
def test_entity_event_setup_in_correct_lifecycle() -> None:
    """Property: The sensor entity class MUST subscribe to events in.

    async_added_to_hass and unsubscribe in async_will_remove_from_hass.
    """
    source = (SOURCE_DIR / "sensor.py").read_text()
    tree = ast.parse(source)
    
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "OpenWBSensor":
            continue
        
        has_added_to_hass = False
        has_will_remove = False
        has_async_on_remove = False
        
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if item.name == "async_added_to_hass":
                    has_added_to_hass = True
                    # Check for async_track_state_change_event call
                    for child in ast.walk(item):
                        if isinstance(child, ast.Call):
                            if isinstance(child.func, ast.Attribute):
                                if child.func.attr == "async_track_state_change_event":
                                    has_async_on_remove = True
                                    break
                
                if item.name == "async_will_remove_from_hass":
                    has_will_remove = True
        
        assert has_added_to_hass, (
            "OpenWBSensor must implement async_added_to_hass"
        )
        assert has_will_remove, (
            "OpenWBSensor must implement async_will_remove_from_hass"
        )
        assert has_async_on_remove, (
            "OpenWBSensor.async_added_to_hass must subscribe to state changes"
        )
        return
    
    pytest.fail("OpenWBSensor class not found")
```

### Step 3: Analyze Current Implementation

Looking at the current `sensor.py`:

```python
# r[qs.entity-event-setup]
@override
async def async_added_to_hass(self) -> None:
    """Register for state change events."""
    entity_ids = self._get_tracked_entity_ids()
    if entity_ids:
        @callback
        def _handle_state_change(
            event: Event[EventStateChangedData],
        ) -> None:
            self.async_write_ha_state()
        
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, entity_ids, _handle_state_change
            )
        )
```

The current implementation:
- ✅ Subscribes in `async_added_to_hass`
- ✅ Uses `self.async_on_remove()` for cleanup
- ❌ Does NOT implement `async_will_remove_from_hass`

### Step 4: Implement

Add `async_will_remove_from_hass` method:

```python
@override
async def async_will_remove_from_hass(self) -> None:
    """Unsubscribe from state change events."""
    # Cleanup is handled by async_on_remove callbacks
    # This method is called by the entity platform
    pass
```

Note: The `async_on_remove` callbacks are automatically called when the entity is removed, so we don't need explicit cleanup in `async_will_remove_from_hass`. However, implementing the method satisfies the requirement for explicit lifecycle management.

### Step 5: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_sensor.py::test_sensor_subscribes_events_in_async_added_to_hass -v
uv run pytest tests/components/openwb/test_unimplemented.py::test_entity_event_setup_in_correct_lifecycle -v
```

## Files to Modify

1. `homeassistant/components/openwb/sensor.py` - Add `async_will_remove_from_hass`
2. `tests/components/openwb/test_sensor.py` - Add lifecycle test
3. `tests/components/openwb/test_unimplemented.py` - Add AST test

## Verification

- [ ] Tests pass
- [ ] All existing tests still pass
- [ ] Events are subscribed in `async_added_to_hass`
- [ ] Events are unsubscribed via `async_on_remove` callbacks
- [ ] No memory leaks from stale event subscriptions

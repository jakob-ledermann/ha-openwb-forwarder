# Implementation Plan: Dynamic Component Discovery (r[ent.dynamic])

## Requirement

r[ent.dynamic] The integration MUST support dynamic addition of new components via MQTT discovery.

> **Why:** Users may add PV inverters, batteries, or vehicles after the initial integration setup. Dynamic discovery ensures new components are automatically detected and forwarded without requiring the user to remove and re-add the integration.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_hub.py - Add test for dynamic discovery:

# r[verify ent.dynamic]
async def test_dynamic_component_discovery_after_setup(hass: HomeAssistant) -> None:
    """Property: For ANY component discovered via MQTT AFTER initial setup,.

    the Hub MUST dynamically add it to components without requiring
    integration reload.
    """
    entry = MockConfigEntry(
        domain="openwb",
        data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883},
    )
    entry.add_to_hass(hass)
    
    hub = Hub(hass, entry)
    
    # Initial setup with one PV component
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Alpha", "type": "pv"},
    )
    assert "pv_1" in hub.components
    assert len(hub.components) == 1
    
    # Simulate adding a second PV component after setup
    hub._handle_component_config(
        "openWB/system/device/1/component/2/config",
        {"name": "PV Beta", "type": "pv"},
    )
    
    # Verify both components exist
    assert "pv_2" in hub.components
    assert len(hub.components) == 2
    
    # Verify repair issue is created for new component
    issues = ir.async_get(hass)
    issue = issues.async_get_issue("openwb", "new_component_unconfigured")
    assert issue is not None
```

### Step 2: Write Sensor Platform Test

```python
# test_sensor.py - Add test for dynamic entity creation:

# r[verify ent.dynamic]
async def test_sensor_entity_created_dynamically(hass: HomeAssistant) -> None:
    """Property: When a new component is discovered after setup,.

    sensor entities MUST be created dynamically without reload.
    """
    hub = Hub(
        hass,
        MockConfigEntry(
            domain="openwb", data={CONF_HOST: "192.168.1.100", CONF_PORT: 1883}
        ),
    )
    
    # Setup with one component
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV Alpha", "type": "pv"},
    )
    
    entities_before, _ = await _setup_with_hub(hass, hub)
    count_before = len(entities_before)
    
    # Dynamically add a second component
    hub._handle_component_config(
        "openWB/system/device/1/component/2/config",
        {"name": "PV Beta", "type": "pv"},
    )
    
    # Wait for entity creation
    await hass.async_block_till_done()
    
    # Verify new entities were created
    entity_count_after = 0
    for platforms in hass.data[DATA_ENTITY_PLATFORM].values():
        for p in platforms:
            entity_count_after += len(p.entities)
    
    # Should have more entities now (2 PV components × 2 sensors each = 4)
    assert entity_count_after > count_before
```

### Step 3: Analyze Current Implementation

Looking at the current `hub.py`:

```python
def _handle_component_config(self, topic: str, payload: dict) -> None:
    # ... component creation ...
    
    if is_new:
        self._known_components.add(comp_key)
        # r[ent.dynamic] r[disc.notify]
        self._schedule_on_event_loop(
            self._notify_new_component, comp_key, component
        )
        self._schedule_on_event_loop(
            async_dispatcher_send,
            self.hass,
            SIGNAL_COMPONENT_DISCOVERED,
            comp_key,
        )
```

The current implementation:
- ✅ Detects new components
- ✅ Creates repair issues
- ✅ Sends dispatcher signal
- ✅ Sensor platform subscribes to dispatcher signal

The implementation already supports dynamic discovery! The test should verify this works end-to-end.

### Step 4: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_hub.py::test_dynamic_component_discovery_after_setup -v
uv run pytest tests/components/openwb/test_sensor.py::test_sensor_entity_created_dynamically -v
```

## Files to Modify

1. `tests/components/openwb/test_hub.py` - Add dynamic discovery test
2. `tests/components/openwb/test_sensor.py` - Add dynamic entity creation test

## Verification

- [ ] Tests pass
- [ ] All existing tests still pass
- [ ] New components are detected dynamically
- [ ] Repair issues are created for unconfigured components
- [ ] Sensor entities are created without reload
- [ ] State forwarding begins for new components

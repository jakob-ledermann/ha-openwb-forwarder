# Implementation Plan: Component Removal Handling (r[ent.remove])

## Requirement

r[ent.remove] The integration MUST handle component removal gracefully.

> **Why:** If a PV inverter or battery is decommissioned, the integration should stop forwarding data for it and clean up associated entities. Without proper removal handling, stale entities would remain in HA, showing outdated data and confusing users.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Tests

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify ent.remove]
async def test_removed_component_removes_entities(hass: HomeAssistant) -> None:
    """Property: For ANY component key that was previously present in.

    hub.components but is subsequently removed, calling async_setup_entry
    with the updated hub MUST produce zero sensor entities whose
    component_key matches the removed key.
    """
    # Setup: Create hub with PV component, set up entities
    hub = Hub(hass, MockConfigEntry(...))
    hub._handle_component_config(
        "openWB/system/device/1/component/1/config",
        {"name": "PV", "type": "pv"},
    )
    hub.components["pv_1"].data_points["openWB/set/pv/1/get/power"] = "sensor.pv"
    
    entities, _ = await _setup_with_hub(hass, hub)
    assert len(entities) > 0  # Entities exist
    
    # Remove component
    del hub._components["pv_1"]
    
    # Trigger entity cleanup
    # This is what we need to implement
    await hub._handle_component_removal("pv_1")
    
    # Verify entities are removed or unavailable
    assert len(entities) == 0  # OR assert all(e.available is False for e in entities)
```

### Step 2: Implement Removal Logic

In `hub.py`, add a method to handle component removal:

```python
async def _handle_component_removal(self, comp_key: str) -> None:
    """Handle removal of a discovered component.

    Removes the component from internal state and notifies the entity platform
    to remove associated entities.
    """
    if comp_key not in self._components:
        return
    
    component = self._components.pop(comp_key)
    _LOGGER.info("Component %s removed: %s", comp_key, component.name)
    
    # Notify entity platform to remove entities
    async_dispatcher_send(
        self.hass,
        SIGNAL_COMPONENT_REMOVED,
        comp_key,
    )
```

### Step 3: Update Sensor Platform

In `sensor.py`, subscribe to the removal signal:

```python
# In async_setup_entry:
entry.async_on_unload(
    async_dispatcher_connect(
        hass, SIGNAL_COMPONENT_REMOVED, _remove_entities_for_component
    )
)

def _remove_entities_for_component(comp_key: str) -> None:
    """Remove entities for a removed component."""
    # Find and remove entities with matching component_key
    for platform in hass.data[DATA_ENTITY_PLATFORM].values():
        for p in platform:
            entities_to_remove = [
                eid for eid, e in p.entities.items()
                if hasattr(e, '_component_key') and e._component_key == comp_key
            ]
            for eid in entities_to_remove:
                p.async_remove_entity(eid)
```

### Step 4: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_removed_component_removes_entities -v
```

### Step 5: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `homeassistant/components/openwb/hub.py` - Add `_handle_component_removal` method
2. `homeassistant/components/openwb/sensor.py` - Subscribe to removal signal
3. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement test
4. `tests/components/openwb/test_hub.py` - Add unit test for removal logic

## Verification

- [ ] Test passes without skip
- [ ] All existing tests still pass
- [ ] Entity is removed or marked unavailable when component is removed
- [ ] No memory leaks from stale entity references

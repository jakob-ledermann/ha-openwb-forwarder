# E2E Test Plan: OpenWB Integration

## Overview

E2E tests verify the full user experience: config flow → MQTT discovery → options flow → entity creation → state forwarding → repair issues. These tests run against a live HA instance with a real MQTT broker and the OpenWB integration.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Docker Compose Stack                                           │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │  Mosquitto   │  │  HA + OpenWB │  │  Test Runner         │  │
│  │  (MQTT)      │  │  Integration │  │  (pytest)            │  │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘  │
│         │                 │                      │              │
│         └─────────────────┴──────────────────────┘              │
│                    MQTT + HA REST API                           │
└─────────────────────────────────────────────────────────────────┘
```

**Key insight:** The integration connects TO the wallbox's MQTT broker. In E2E tests, we simulate the wallbox by publishing MQTT messages that the integration subscribes to. The test runner uses the HA REST API to verify entity creation and state.

## Current Issues with Existing Tests

1. **Incorrect MQTT topics:** Tests publish to `openWB/set/pv/1/config` instead of `openWB/system/device/1/component/1/config`
2. **Wrong direction:** Tests publish state to topics the integration SUBSCRIBES to, but the integration expects these from the wallbox, not from HA
3. **Missing options flow:** No test covers the user configuring entity mappings via the options flow
4. **Missing repair issues:** No test verifies repair issue creation for new components
5. **Missing reauth flow:** No test covers credential updates
6. **Python 3.12 Dockerfile:** Should use Python 3.14

## Test Scenarios (Full User Experience)

### Scenario 1: Fresh Installation
**User story:** User installs OpenWB integration, configures MQTT connection, discovers components.

```
1. User opens Settings → Devices & Services → Add Integration → OpenWB
2. User enters MQTT broker host (mosquitto), port (1883)
3. Integration tests connectivity (r[cfg.test])
4. Config entry created (r[cfg.setup], r[cfg.host], r[cfg.port])
5. Integration connects to MQTT broker (r[mqtt.connect])
6. Integration subscribes to discovery topics (r[disc.device], r[disc.component], r[disc.vehicle])
7. Wallbox publishes component configs (simulated via MQTT)
8. Integration detects PV, battery, vehicle (r[disc.pv], r[disc.bat], r[disc.vehicle.soc])
9. Repair issue created for unconfigured component (r[disc.notify], r[disc.actionable])
10. User opens options flow, maps data points to HA entities
11. Sensor entities created (r[sen.pv], r[sen.bat], r[sen.vehicle])
12. Integration subscribes to state changes (r[fwd.event])
13. State forwarding begins (r[fwd.pv.power], r[fwd.bat.power], etc.)
```

### Scenario 2: Dynamic Component Discovery
**User story:** User adds a new PV inverter after initial setup.

```
1. Integration already running with existing components
2. New PV component publishes config message
3. Integration detects new component (r[ent.dynamic])
4. Repair issue created (r[disc.notify])
5. User opens options flow, maps new component
6. New sensor entities created
7. State forwarding begins for new component
```

### Scenario 3: Component Removal
**User story:** User removes a PV inverter.

```
1. Integration running with PV component configured
2. PV component stops publishing config messages
3. Integration detects removal after timeout
4. Repair issue created (r[disc.removal-notify], r[disc.removal-actionable])
5. User can remove stale entities via options flow
```

### Scenario 4: Firmware Compatibility
**User story:** User has incompatible firmware.

```
1. Integration connects to MQTT broker
2. Wallbox publishes firmware version "1.0.0"
3. Integration detects incompatible version (r[fw.detect])
4. Repair issue created (r[fw.warn])
5. User sees warning in HA UI
```

### Scenario 5: Reauthentication
**User story:** User changes MQTT password.

```
1. Integration running with valid credentials
2. MQTT password changed
3. Integration detects connection failure
4. Reauth flow triggered (r[err.reauth], r[qs.reauthentication-flow])
5. User enters new credentials
6. Integration reconnects
```

## Test Implementation Plan

### Phase 1: Fix Existing E2E Tests

1. **Fix Dockerfile** to use Python 3.14
2. **Fix MQTT topics** to match actual integration topics
3. **Fix test_ha_integration.py** to test correct flow

### Phase 2: Add Config Flow E2E Tests

```python
class TestConfigFlowE2E:
    def test_fresh_installation(self, ha_api, mqtt_pub):
        """Full flow: add integration → enter host/port → config entry created."""
        
    def test_connection_test_on_setup(self, ha_api, mqtt_pub_broker):
        """Config flow tests connectivity before creating entry."""
        
    def test_connection_failure_shows_error(self, ha_api, mqtt_pub_wrong_host):
        """Config flow shows error when connection fails."""
        
    def test_duplicate_entry_prevented(self, ha_api, mqtt_pub):
        """Second config entry for same host is rejected."""
```

### Phase 3: Add Discovery E2E Tests

```python
class TestDiscoveryE2E:
    def test_pv_discovery_creates_entities(self, ha_api, mqtt_pub):
        """Publishing PV config creates PV sensor entities."""
        
    def test_battery_discovery_creates_entities(self, ha_api, mqtt_pub):
        """Publishing battery config creates battery sensor entities."""
        
    def test_vehicle_discovery_creates_entities(self, ha_api, mqtt_pub):
        """Publishing vehicle config creates vehicle sensor entities."""
        
    def test_repair_issue_for_unconfigured(self, ha_api, mqtt_pub):
        """Discovery creates repair issue for unconfigured components."""
```

### Phase 4: Add Options Flow E2E Tests

```python
class TestOptionsFlowE2E:
    def test_entity_mapping_stored(self, ha_api, mqtt_pub):
        """Options flow stores entity mappings in config_entry.options."""
        
    def test_options_flow_shows_discovered_components(self, ha_api, mqtt_pub):
        """Options flow shows all discovered components."""
        
    def test_options_flow_abort_when_no_components(self, ha_api, mqtt_pub):
        """Options flow aborts when no components discovered."""
```

### Phase 5: Add State Forwarding E2E Tests

```python
class TestStateForwardingE2E:
    def test_pv_power_forwarded(self, ha_api, mqtt_pub):
        """HA entity state change is forwarded to MQTT topic."""
        
    def test_battery_soc_forwarded(self, ha_api, mqtt_pub):
        """Battery SOC is forwarded to wallbox."""
        
    def test_vehicle_soc_forwarded(self, ha_api, mqtt_pub):
        """Vehicle SOC is forwarded to wallbox."""
        
    def test_multiple_topics_forwarded(self, ha_api, mqtt_pub):
        """Single entity mapped to multiple topics publishes to all."""
```

### Phase 6: Add Repair Issue E2E Tests

```python
class TestRepairIssuesE2E:
    def test_firmware_incompatible_creates_issue(self, ha_api, mqtt_pub):
        """Incompatible firmware creates repair issue."""
        
    def test_firmware_compatible_no_issue(self, ha_api, mqtt_pub):
        """Compatible firmware does not create repair issue."""
        
    def test_component_removal_creates_issue(self, ha_api, mqtt_pub):
        """Component removal creates repair issue."""
```

### Phase 7: Add Full Flow E2E Tests

```python
class TestFullFlowE2E:
    def test_complete_user_journey(self, ha_api, mqtt_pub):
        """Full user journey: install → discover → configure → forward."""
        
    def test_dynamic_discovery_after_setup(self, ha_api, mqtt_pub):
        """New component discovered after initial setup."""
        
    def test_reauth_flow(self, ha_api, mqtt_pub):
        """Reauthentication after credential change."""
```

## MQTT Topic Reference

The integration subscribes to these topics:

| Topic Pattern | Purpose | Integration Handler |
|--------------|---------|---------------------|
| `openWB/system/device/+/config` | Device discovery | `_handle_device_config` |
| `openWB/system/device/+/component/+/config` | Component discovery | `_handle_component_config` |
| `openWB/vehicle/+/soc_module/config` | Vehicle discovery | `_handle_vehicle_config` |
| `openWB/system/device/+/get/firmware_version` | Firmware detection | `_handle_firmware_version` |

The integration publishes to these topics (via `publish_state`):

| Topic Pattern | Purpose |
|--------------|---------|
| `openWB/set/pv/{id}/get/power` | PV power forwarding |
| `openWB/set/pv/{id}/get/exported` | PV energy forwarding |
| `openWB/set/bat/{id}/get/power` | Battery power forwarding |
| `openWB/set/bat/{id}/get/soc` | Battery SOC forwarding |
| `openWB/set/bat/{id}/get/imported` | Battery imported energy |
| `openWB/set/bat/{id}/get/exported` | Battery exported energy |
| `openWB/set/vehicle/{id}/get/soc` | Vehicle SOC forwarding |

## Success Criteria

1. All E2E tests pass against a live HA instance
2. Tests cover the full user experience (config → discovery → options → forwarding → repair)
3. Tests use correct MQTT topics matching the integration's actual subscriptions
4. Tests verify entity creation, state updates, and repair issues
5. Docker setup uses Python 3.14
6. Tests are excluded from unit test collection (via conftest.py)

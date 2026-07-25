# OpenWB Integration Development Plan

## Overview

Forward PV production data and battery SOC from Home Assistant sensor entities to an OpenWB2 wallbox via MQTT (paho-mqtt, direct connection to OpenWB2's built-in broker).

## Key Decisions

- **MQTT not HTTP**: OpenWB2's HTTP simpleAPI only supports chargepoint control. PV/battery data requires MQTT topics.
- **paho-mqtt direct**: User explicitly chose direct paho-mqtt over HA MQTT integration.
- **OpenWB2 built-in broker**: The wallbox has its own MQTT broker.
- **Generic sensor entities**: User-configured entity IDs during setup.
- **tracey for spec coverage**: Specs use markdown with `r[req.id]` markers.

## Phase 0: Dev Environment Bootstrap (DONE)

- [x] Fix Dockerfile.dev for Debian 13 (remove deprecated apt-key)
- [x] Fix devcontainer.json (add Node.js feature)
- [x] Build and start devcontainer
- [x] Fetch upstream and merge (16,366 commits)
- [x] Create AGENTS.md with git workflow rules
- [x] Update CLAUDE.md to import AGENTS.md
- [x] Create PLAN.md
- [ ] Create spec/design.md with tracey requirements
- [ ] Create .config/tracey/config.styx

## Phase 1: Fix Foundation

### 1.1 Fix hub.py
- Remove `print()` statements, use proper logging
- Fix `asyncio.get_event_loop()` → use `hass.loop`
- Fix `.contains()` → use `in` operator
- Fix `self.entry` reference (store in Hub.__init__)
- Replace `TODO` placeholders with proper entity ID mapping
- Add proper MQTT connection management

### 1.2 Fix __init__.py
- Rename `New_NameConfigEntry` → `OpenWBConfigEntry`
- Fix `entry.runtime_data.entityIds` → use Hub's entity tracking
- Add proper event listener cleanup

### 1.3 Fix config_flow.py
- Remove `PlaceholderHub` class
- Implement real MQTT connection test
- Add proper error handling
- Add reauthentication flow

### 1.4 Create sensor.py
- Implement SensorEntity for PV power, battery SOC, vehicle SOC
- Use entity descriptions for sensor definitions
- Implement proper unique IDs and device info

### 1.5 Update manifest.json
- Remove unnecessary dependencies (file_upload, http)
- Add proper IoT class and documentation

## Phase 2: Core Features

### 2.1 MQTT Component Discovery
- Subscribe to `openWB/system/device/+/config`
- Subscribe to `openWB/system/device/+/component/+/config`
- Subscribe to `openWB/vehicle/+/soc_module/config`
- Auto-detect PV inverters, batteries, vehicles

### 2.2 State Forwarding
- Subscribe to HA state change events
- Map HA entities to OpenWB MQTT topics
- Publish state changes to OpenWB2

### 2.3 Entity Management
- Dynamic entity addition/removal
- Entity dependency tracking
- Proper cleanup on unload

## Phase 3: Quality & Testing

### 3.1 Test Coverage
- Unit tests for hub, config_flow, sensor
- Integration tests for MQTT communication
- Mock MQTT broker for testing

### 3.2 Documentation
- Update strings.json with proper translations
- Add integration documentation
- Update quality_scale.yaml

### 3.3 Code Quality
- Run pre-commit hooks
- Fix linting issues
- Ensure type annotations

## OpenWB2 MQTT Topics

### PV (Inverter) Data
- `openWB/set/pv/{componentId}/get/power` — Power in watts
- `openWB/set/pv/{componentId}/get/exported` — Exported energy in Wh

### Battery Data
- `openWB/set/bat/{componentId}/get/power` — Power in watts
- `openWB/set/bat/{componentId}/get/soc` — State of charge in %
- `openWB/set/bat/{componentId}/get/imported` — Imported energy in Wh
- `openWB/set/bat/{componentId}/get/exported` — Exported energy in Wh

### Vehicle Data
- `openWB/set/vehicle/{vehicleId}/get/soc` — State of charge in %
- `openWB/set/vehicle/{vehicleId}/get/range` — Range in km

### Discovery Topics
- `openWB/system/device/+/config` — Device configuration
- `openWB/system/device/+/component/+/config` — Component configuration
- `openWB/vehicle/+/soc_module/config` — Vehicle SOC module configuration

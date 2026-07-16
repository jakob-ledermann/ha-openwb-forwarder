# OpenWB Integration Design Specification

## Overview

This specification defines requirements for the OpenWB integration that forwards PV production data and battery SOC from Home Assistant sensor entities to an OpenWB2 wallbox via MQTT.

## Requirements

### Configuration Flow

r[cfg.setup] The integration MUST provide a UI-based configuration flow for setup.

r[cfg.host] The configuration flow MUST collect the OpenWB2 MQTT broker host address.

r[cfg.port] The configuration flow MUST collect the MQTT broker port (default: 1883).

r[cfg.auth] The configuration flow MUST support optional MQTT authentication (username/password).

r[cfg.test] The configuration flow MUST test MQTT connectivity before creating the config entry.

r[cfg.unique] The configuration flow MUST prevent duplicate config entries for the same broker host.

### MQTT Connection

r[mqtt.connect] The integration MUST connect to the OpenWB2 built-in MQTT broker using paho-mqtt.

r[mqtt.reconnect] The integration MUST automatically reconnect on MQTT disconnection.

r[mqtt.clean] The integration MUST cleanly disconnect from MQTT on integration unload.

### Component Discovery

r[disc.device] The integration MUST subscribe to `openWB/system/device/+/config` for device discovery.

r[disc.component] The integration MUST subscribe to `openWB/system/device/+/component/+/config` for component discovery.

r[disc.vehicle] The integration MUST subscribe to `openWB/vehicle/+/soc_module/config` for vehicle discovery.

r[disc.pv] The integration MUST detect PV inverter components from device configuration.

r[disc.bat] The integration MUST detect battery components from device configuration.

r[disc.vehicle.soc] The integration MUST detect vehicle SOC modules from vehicle configuration.

### State Forwarding

r[fwd.pv.power] The integration MUST forward PV power sensor state to `openWB/set/pv/{id}/get/power`.

r[fwd.pv.energy] The integration MUST forward PV energy sensor state to `openWB/set/pv/{id}/get/exported`.

r[fwd.bat.power] The integration MUST forward battery power sensor state to `openWB/set/bat/{id}/get/power`.

r[fwd.bat.soc] The integration MUST forward battery SOC sensor state to `openWB/set/bat/{id}/get/soc`.

r[fwd.bat.imported] The integration MUST forward battery imported energy to `openWB/set/bat/{id}/get/imported`.

r[fwd.bat.exported] The integration MUST forward battery exported energy to `openWB/set/bat/{id}/get/exported`.

r[fwd.vehicle.soc] The integration MUST forward vehicle SOC sensor state to `openWB/set/vehicle/{id}/get/soc`.

r[fwd.event] The integration MUST subscribe to HA state change events for configured entities.

r[fwd.filter] The integration MUST only forward state changes for configured entity mappings.

### Sensor Entities

r[sen.pv] The integration MUST create sensor entities for PV power and energy.

r[sen.bat] The integration MUST create sensor entities for battery power, SOC, and energy.

r[sen.vehicle] The integration MUST create sensor entities for vehicle SOC.

r[sen.unique] All sensor entities MUST have unique IDs based on component IDs.

r[sen.device] All sensor entities MUST be associated with their parent device.

r[sen.unit] Sensor entities MUST have appropriate units (W, Wh, %, km).

### Entity Management

r[ent.dynamic] The integration MUST support dynamic addition of new components via MQTT discovery.

r[ent.remove] The integration MUST handle component removal gracefully.

r[ent.cleanup] The integration MUST clean up all resources on config entry unload.

### Error Handling

r[err.mqtt] The integration MUST raise ConfigEntryNotReady on MQTT connection failure.

r[err.timeout] The integration MUST handle MQTT connection timeouts gracefully.

r[err.reauth] The integration MUST support reauthentication for MQTT credentials.

### Quality

r[qual.logging] The integration MUST use proper logging (not print statements).

r[qual.async] The integration MUST use async operations for MQTT communication.

r[qual.typing] The integration MUST have complete type annotations.

r[qual.test] The integration MUST have test coverage for core functionality.

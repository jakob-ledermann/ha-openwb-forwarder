# OpenWB Integration Design Specification

## Overview

The OpenWB integration helps Home Assistant users forward energy data — PV production, battery state, and vehicle charging status — to an OpenWB2 wallbox via MQTT. This enables the wallbox to implement intelligent charge scheduling: prioritizing solar self-consumption by charging the electric vehicle only when excess PV energy is available, and coordinating battery storage with vehicle charging to minimize grid import.

## Referenced Sources

- [OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — MQTT topic structure for discovery, forwarding, system config, and native component support.
- [openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — Internal MQTT topic routing for PV, battery, vehicle, and component type detection.
- [OpenWB2 simpleAPI](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.1.9%3Asimpleapi) — Built-in data sources and native component support (Modbus, HTTP).
- [paho-mqtt documentation](https://eclipse.dev/paho/files/paho.mqtt.python/html/) — MQTT client library API, connection lifecycle, and threading model.
- [HA Integration Setup](https://developers.home-assistant.io/docs/integration_setup_failures/) — Config entry lifecycle, ConfigEntryNotReady, and reauthentication flows.
- [HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — Entity unique_id persistence, entity ID stability, and device grouping.
- [HA Event Listeners](https://developers.home-assistant.io/docs/integration_listen_events/) — State change event handling and entity filtering.
- [HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — Issue creation, actionable repairs, and RepairsFlow.
- [HA State Attributes](https://developers.home-assistant.io/docs/core/entity/state-object/) — How `unit_of_measurement` is stored in entity state attributes.
- [HA FAQ unique_id](https://www.home-assistant.io/faq/unique_id/) — Entity ID stability and customization persistence.
- [openWB2mqtt](https://github.com/a529987659852/openwb2mqtt) — Community MQTT bridge for OpenWB2, firmware compatibility notes and issues.

## Taxonomy

| Term | Definition |
|------|------------|
| Wallbox | An OpenWB2 electric vehicle charging station with built-in MQTT broker and charge scheduling firmware. |
| MQTT broker | The message broker embedded in the wallbox. The integration connects to this broker to receive discovery data and publish forwarded state. |
| Component | A hardware or virtual entity managed by the wallbox: a PV inverter, battery, or charge controller. Discovered via MQTT config topics. |
| Data point | A specific measurement or control topic on a component (e.g., power, SOC, imported energy). |
| Entity mapping | The user-configured association between an HA sensor entity and a component data point, stored in `config_entry.options`. |
| Stable identifier | A device-unique value (serial number, MAC, UUID) used as the base for HA entity unique_ids to preserve history across reconfigurations. |
| Forwarding | The act of writing HA entity state values to the wallbox's MQTT set-topics so the wallbox can use them for charge decisions. |
| Unit of measurement | The HA state attribute indicating the physical unit of an entity's state value (e.g., "W", "kWh", "%"). Stored in `state.attributes["unit_of_measurement"]`. |
| Conversion factor | The multiplier applied to a source value to convert it from the source unit to the target unit (e.g., 1000 for kW→W). |
| Native support | A component that the wallbox can read directly via Modbus, HTTP, or other built-in protocols without needing HA to forward data. |

## Requirements

### Configuration Flow

r[cfg.setup] The integration MUST provide a UI-based configuration flow for setup.

> **Why:** Home Assistant's UI-first principle requires all integrations to be configurable through the UI. Users should not need to edit YAML files. A config flow also enables validation, error handling, and reauthentication — all of which are difficult with YAML-based setup.
> ([HA Integration Setup](https://developers.home-assistant.io/docs/integration_setup_failures/))

r[cfg.host] The configuration flow MUST collect the OpenWB2 MQTT broker host address.

> **Why:** The wallbox runs its own MQTT broker on its local network IP. The user must specify this address so HA can connect. Using the wallbox's IP (rather than a cloud endpoint) keeps traffic local and avoids cloud dependencies.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi))

r[cfg.port] The configuration flow MUST collect the MQTT broker port (default: 1883).

> **Why:** While 1883 is the standard MQTT port, some users run non-standard configurations (e.g., custom port mappings, multiple brokers on one host). Making the port configurable avoids forcing users to reconfigure their network for the integration.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — broker ports 1883, 9001, 8883, 9002)

r[cfg.auth] The configuration flow MUST support optional MQTT authentication (username/password).

> **Why:** The OpenWB2's built-in broker ships without authentication by default, but users who expose their MQTT broker to a broader network should be able to secure it. Making auth optional avoids requiring it for the common local-only setup while still supporting hardened configurations.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — user management and roles)

r[cfg.test] The configuration flow MUST test MQTT connectivity before creating the config entry.

> **Why:** A misconfigured host or port will silently prevent the integration from working. Testing connectivity during setup gives the user immediate feedback and prevents creating a config entry that will immediately fail with r[err.mqtt].
> ([HA ConfigEntryNotReady](https://developers.home-assistant.io/docs/integration_setup_failures/))

r[cfg.unique] The configuration flow MUST prevent duplicate config entries for the same broker host.

> **Why:** Multiple config entries for the same wallbox would cause duplicate MQTT subscriptions and duplicate state forwarding, which wastes resources and can cause confusing behavior in the UI (e.g., duplicate entities). Unique ID enforcement prevents accidental duplication.

r[cfg.unit.validate] When the user selects an entity for a data point in the options flow, the integration MUST validate the entity's `unit_of_measurement` against the accepted units for that data type (as defined in r[fwd.unit.rules]).

> **Why:** Validating at configuration time gives the user immediate feedback about unit mismatches rather than discovering the problem later when the wallbox receives incorrect data.

r[cfg.unit.error] If the selected entity's unit is not accepted, the integration MUST show a per-field error on that data point's selector, including the entity ID, the detected unit, and the expected unit.

> **Why:** Per-field errors clearly indicate which mapping is problematic and what the user needs to fix. The error message should guide the user to create a template helper entity to perform the conversion manually.
> ([HA Options Flow](https://developers.home-assistant.io/docs/data_entry_flow/) — per-field errors via `errors` dict on `async_show_form`)

r[cfg.unit.none] If the selected entity has no `unit_of_measurement` attribute, the integration MUST treat the value as already in the expected unit (conversion factor = 1).

> **Why:** Some entities (particularly custom integrations or template entities) may not declare a unit_of_measurement even though the numeric value is correct. Treating these as already-correct avoids unnecessary rejection while still validating entities with explicit units.

r[cfg.unit.revalidate] When the options flow is opened, the integration MUST re-validate the `unit_of_measurement` of all previously selected entities and reflect any changes in the form (e.g., showing errors for entities whose units have become unsupported).

> **Why:** A unit that was valid at configuration time may become invalid later (e.g., if the source entity changes its unit after a device reconfiguration). Re-validating on options flow open ensures the user sees current status and can fix problems without needing to remove and re-add the integration.

### MQTT Connection

r[mqtt.connect] The integration MUST connect to the OpenWB2 built-in MQTT broker using paho-mqtt.

> **Why:** paho-mqtt is the standard Python MQTT client and is already a declared dependency. Using it directly (rather than through the HA MQTT integration) gives full control over connection lifecycle, QoS settings, and topic subscriptions without requiring the user to also configure the HA MQTT integration.
> ([paho-mqtt documentation](https://eclipse.dev/paho/files/paho.mqtt.python/html/))

r[mqtt.reconnect] The integration MUST automatically reconnect on MQTT disconnection.

> **Why:** MQTT connections can drop due to network issues, wallbox restarts, or broker overloads. Without automatic reconnection, the integration would permanently stop forwarding data until manually reloaded — a poor user experience for a system that should be resilient.
> ([paho-mqtt reconnect](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html) — `reconnect()` and `loop_forever()` handle reconnection)

r[mqtt.clean] The integration MUST cleanly disconnect from MQTT on integration unload.

> **Why:** Leaving a stale MQTT connection open after unload (e.g., during HA shutdown or integration reload) can cause the broker to retain ghost subscriptions and prevents clean reconnection when the integration starts again. Clean shutdown ensures deterministic behavior. See also r[ent.cleanup].
> ([paho-mqtt disconnect](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html) — `disconnect()` and `loop_stop()`)

### Component Discovery

r[disc.device] The integration MUST subscribe to `openWB/system/device/+/config` for device discovery.

> **Why:** The wallbox publishes its configured devices (inverters, batteries, charge controllers) on this topic. Subscribing here is the entry point for discovering what hardware is available. Without device discovery, the integration would have no knowledge of PV inverters or batteries to forward data to.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — device and component config topics)

r[disc.component] The integration MUST subscribe to `openWB/system/device/+/component/+/config` for component discovery.

> **Why:** Each device can contain multiple components (e.g., a hybrid inverter may expose both a PV and a battery component). The component config topic provides the component type and ID needed to construct the correct set-topics for data forwarding.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — topic routing for pv, bat, vehicle)

r[disc.vehicle] The integration MUST subscribe to `openWB/vehicle/+/soc_module/config` for vehicle discovery.

> **Why:** Vehicles configured in the wallbox publish their SOC module configuration separately. This topic tells the integration which vehicles have MQTT-based SOC sources and what topic to write vehicle SOC data to.

r[disc.pv] The integration MUST detect PV inverter components from device configuration.

> **Why:** Only PV components need power and energy forwarding. The component type field in the config message distinguishes PV inverters from batteries and other component types, allowing the integration to create the correct topic mappings.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — `process_pv_topic`)

r[disc.bat] The integration MUST detect battery components from device configuration.

> **Why:** Battery components require a different set of topics than PV (power, SOC, imported, exported energy). Correct type detection ensures the integration subscribes to and publishes on the right topics for each component type.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — `process_bat_topic`)

r[disc.vehicle.soc] The integration MUST detect vehicle SOC modules from vehicle configuration.

> **Why:** Not all vehicles use MQTT for SOC reporting — some use HTTP or other protocols. The SOC module config indicates the module type; only MQTT-type modules should have their SOC forwarded by this integration.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — `process_vehicle_topic`)

r[disc.isolation] Each discovered component instance MUST be stored and managed independently. Registering, updating, or removing one component instance MUST NOT mutate, overwrite, or invalidate the data point mappings, stable IDs, or configuration state of any other component instance — including instances of the same type (e.g., two PV inverters).

> **Why:** A single installation may have multiple PV inverters, multiple batteries, or multiple vehicles, each mapped to different HA entities. If component state were shared or coupled, registering a second PV inverter could corrupt the first one's entity mapping, causing it to forward the wrong data or stop forwarding entirely. The wallbox firmware may independently cascade MQTT publishes across components — that is the firmware's responsibility, not the integration's.

### State Forwarding

r[fwd.pv.power] The integration MUST forward PV power sensor state to `openWB/set/pv/{id}/get/power`.

> **Why:** The wallbox uses PV power data to determine how much excess solar energy is available for charging. Without this, the wallbox cannot implement solar-priority charging and would charge from the grid even when free solar energy is available.
> ([openWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — `openWB/set/pv/{id}/get/power`)

r[fwd.pv.energy] The integration MUST forward PV energy sensor state to `openWB/set/pv/{id}/get/exported`.

> **Why:** Cumulative PV export energy allows the wallbox to track daily energy yields and make longer-term charging decisions. It also enables the wallbox's energy statistics and dashboard to show complete PV data.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — `openWB/set/pv/get/exported`)

r[fwd.bat.power] The integration MUST forward battery power sensor state to `openWB/set/bat/{id}/get/power`.

> **Why:** The wallbox needs to know the battery's instantaneous charge/discharge power to coordinate charging. For example, if the battery is discharging to supply household loads, the wallbox should reduce charging current to avoid grid import.
> ([openWB core setdata.py](https://github.com/openWB/core/blob/master/packages/helpermodules/setdata.py) — `openWB/set/bat/` topics)

r[fwd.bat.soc] The integration MUST forward battery SOC sensor state to `openWB/set/bat/{id}/get/soc`.

> **Why:** Battery SOC tells the wallbox how full the home battery is. The wallbox can use this to prioritize vehicle charging when the battery is nearly full (excess energy would otherwise be exported) or reduce charging when the battery is low.

r[fwd.bat.imported] The integration MUST forward battery imported energy to `openWB/set/bat/{id}/get/imported`.

> **Why:** Cumulative imported energy tracks total grid-to-battery charging. This data enables the wallbox's energy accounting to distinguish between solar-charged and grid-charged battery energy.

r[fwd.bat.exported] The integration MUST forward battery exported energy to `openWB/set/bat/{id}/get/exported`.

> **Why:** Cumulative exported energy tracks total battery-to-household discharge. Combined with imported energy, this gives a complete picture of battery utilization for the wallbox's energy management algorithms.

r[fwd.vehicle.soc] The integration MUST forward vehicle SOC sensor state to `openWB/set/vehicle/{id}/get/soc`.

> **Why:** Vehicle SOC allows the wallbox to implement target-SOC charging (stop at 80%, for example) and to display current vehicle charge level in its UI. Without this, the wallbox cannot show or manage the vehicle's charge state.
> ([openWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — `openWB/set/vehicle/` topics)

r[fwd.event] The integration MUST subscribe to HA state change events for configured entities.

> **Why:** Push-based event forwarding (rather than polling) ensures the wallbox receives state updates immediately when they change. This minimizes latency between an HA sensor update and the wallbox adjusting its charge rate, which is critical for responsive solar-priority charging.
> ([HA Event Listeners](https://developers.home-assistant.io/docs/integration_listen_events/) — `async_track_state_change_event`)

r[fwd.filter] The integration MUST only forward state changes for configured entity mappings.

> **Why:** HA fires state change events for all entities in the system. Without filtering, the integration would process millions of irrelevant events, wasting CPU and potentially overwhelming the MQTT broker with unnecessary publishes.
> ([HA Event Listeners](https://developers.home-assistant.io/docs/integration_listen_events/) — `async_track_state_change_event` routes by entity_id for efficient filtering)

r[fwd.match] When a tracked entity's state changes, the integration MUST publish the new state value to every MQTT topic across all components where that entity is mapped. If the entity is not mapped to any topic, the integration MUST silently perform no publish.

> **Why:** A single HA entity may be the data source for multiple wallbox components (e.g., a shared power sensor feeding both a PV and a battery topic). The integration must fan out the state change to all matching topics, not just the first one found. Conversely, if an entity is tracked but not currently mapped to any topic, the integration should not error or log excessively — the mapping may be temporarily empty during configuration.

r[fwd.unit.detect] The integration MUST detect the source entity's `unit_of_measurement` from its HA state attributes at each state change event.

> **Why:** The wallbox expects specific units for each data type (W for power, Wh for energy, % for SOC). Source entities may report in different units (kW, kWh). Detecting the unit at every state change handles cases where the unit changes after configuration (e.g., template entities, entity customization overrides).
> ([HA State Attributes](https://developers.home-assistant.io/docs/core/entity/state-object/) — `unit_of_measurement` in state attributes)

r[fwd.unit.convert] The integration MUST convert source entity values from their detected unit to the wallbox's expected unit before publishing to MQTT.

> **Why:** Without conversion, a PV inverter reporting 2.5 kW would be forwarded as 2.5 instead of 2500 W, causing the wallbox to dramatically underestimate available solar power and make incorrect charging decisions.

r[fwd.unit.rules] The integration MUST apply these conversion factors based on the source unit:

| Data type (topic suffix) | Expected wallbox unit | Accepted source units |
|---|---|---|
| `power` | W | W (×1), kW (×1000), MW (×1000000) |
| `imported`, `exported` | Wh | Wh (×1), kWh (×1000), MWh (×1000000) |
| `soc` | % | % (×1) |

> **Why:** These are the standard SI unit progressions for power and energy measurements commonly used in HA sensor entities. The conversion factors are deterministic and well-defined.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — expected units per topic)

r[fwd.unit.unsupported] If the source entity's `unit_of_measurement` is not in the accepted set for its data type (as defined in r[fwd.unit.rules]), the integration MUST NOT publish to that MQTT topic for that data point.

> **Why:** Publishing a value in the wrong unit (e.g., temperature in °C to a power topic) would cause the wallbox to make nonsensical charging decisions. Silently passing through an unknown unit is worse than not publishing at all — the user is alerted to the problem via a repair issue (r[fwd.unit.repair]) and can fix it.

r[fwd.unit.repair] When a source entity's `unit_of_measurement` is not in the accepted set for its data type, the integration MUST create a repair issue that includes the entity ID, the detected unit, the expected unit, and the data point name. The repair issue MUST be actionable, providing a direct action that opens the integration options flow.

> **Why:** A repair issue alerts the user to the problem at the time it occurs, rather than requiring them to discover it by inspecting the wallbox or MQTT logs. Making it actionable reduces friction — the user can click through to fix the mapping immediately. The issue must include enough context for the user to understand what went wrong and what to do about it (create a template helper entity to convert the unit).
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — `ir.async_create_issue` with `translation_key`)

r[fwd.unit.recovery] When a previously unsupported unit becomes supported again (e.g., the user updates the mapping to point to a template helper with the correct unit, or the source entity's unit changes back), the integration MUST resolve the repair issue by deleting it from the issue registry, and MUST resume publishing to the affected MQTT topic.

> **Why:** Leaving a stale repair issue after the problem is fixed creates confusion — the user sees a warning for something that no longer needs attention. Resolving the issue and resuming publish provides immediate confirmation that the fix worked.
> ([HA Issue Registry](https://developers.home-assistant.io/docs/core/platform/repairs/) — `ir.async_delete_issue`)

r[fwd.unit.init] After saving entity mappings in the options flow, the integration MUST immediately publish the current state of all configured entities to their MQTT topics.

> **Why:** Without immediate publish, the wallbox stays stale until the next state change event. If a sensor updates infrequently (e.g., daily energy totals), the wallbox could wait hours or days before receiving the current value.

### Sensor Entities

r[sen.pv] The integration MUST create sensor entities for PV power and energy.

> **Why:** Sensor entities expose the forwarded data in the HA UI, allowing users to create dashboards, automations, and energy charts based on the PV data that is being sent to the wallbox. Without entities, the data would flow silently with no visibility.

r[sen.bat] The integration MUST create sensor entities for battery power, SOC, and energy.

> **Why:** Users need to monitor battery state in HA for automations (e.g., "notify when battery drops below 20%") and dashboard displays. Sensor entities also enable HA's energy dashboard integration for complete home energy tracking.

r[sen.vehicle] The integration MUST create sensor entities for vehicle SOC.

> **Why:** Vehicle SOC is useful in HA for automations (e.g., "notify when car reaches 80%") and dashboard display. It also enables cross-system automations like adjusting home energy consumption based on vehicle charge state.

r[sen.unique] All sensor entities MUST have unique IDs based on component IDs.

> **Why:** Unique IDs prevent entity duplication across HA restarts and enable the entity registry to track entities across config changes. Without stable unique IDs, HA would create duplicate entities on each restart, cluttering the UI and breaking automations. See also r[ent.id-source].
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — unique_id persistence and entity ID stability)

r[sen.device] All sensor entities MUST be associated with their parent device.

> **Why:** Device grouping organizes related entities under a single device in the HA UI. This makes it clear which sensors belong to which PV inverter, battery, or vehicle, and ensures entity removal cascades correctly when a device is removed.
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — device grouping)

r[sen.unit] Sensor entities MUST have appropriate units (W, Wh, %, km).

> **Why:** Correct units enable HA's unit conversion system, energy dashboard integration, and proper display in the UI. Without units, values are ambiguous and cannot be used in energy calculations or compared across systems.

r[sen.unit.convert] The sensor entity's `native_value` MUST apply the same unit conversion as defined in r[fwd.unit.rules], ensuring the HA entity state matches the value forwarded to the wallbox.

> **Why:** If the HA sensor shows 2.5 (kW) but the wallbox receives 2500 (W), the user sees inconsistent values between HA and the wallbox UI. Converting in both places ensures consistency.

r[sen.unit.avail] When the source entity's `unit_of_measurement` is not in the accepted set for its data type, the sensor entity MUST report as unavailable.

> **Why:** Displaying a converted value when the conversion is impossible would be misleading. Marking the sensor as unavailable signals to the user that the data point is not being forwarded correctly and needs attention (see r[fwd.unit.repair]).

### Entity Management

#### Entity Lifecycle

r[ent.dynamic] The integration MUST support dynamic addition of new components via MQTT discovery.

> **Why:** Users may add PV inverters, batteries, or vehicles after the initial integration setup. Dynamic discovery ensures new components are automatically detected and forwarded without requiring the user to remove and re-add the integration. See r[disc.notify] for how newly discovered components are surfaced to the user.

r[ent.remove] The integration MUST handle component removal gracefully.

> **Why:** If a PV inverter or battery is decommissioned, the integration should stop forwarding data for it and clean up associated entities. Without proper removal handling, stale entities would remain in HA, showing outdated data and confusing users. See r[disc.removal-notify] for how removal is surfaced to the user.

r[ent.cleanup] The integration MUST clean up all resources on config entry unload.

> **Why:** Resources include MQTT subscriptions, event listeners, and scheduled callbacks. Leaking any of these causes memory leaks, duplicate event processing, or orphaned connections. Clean unload is essential for reliable integration reload and HA shutdown.
> ([HA Integration Setup](https://developers.home-assistant.io/docs/integration_setup_failures/) — config entry lifecycle)

#### Entity Identity

r[ent.id-source] The integration MUST derive entity unique_ids from the most stable identifier available in the component's MQTT config message.

> **Why:** Entity unique_ids determine history continuity in HA. Using unstable identifiers (such as the wallbox's sequential slot number) causes history to disconnect when a component is removed and re-added, even if it's the same physical device.
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — unique_id is immutable once set)
> ([HA FAQ unique_id](https://www.home-assistant.io/faq/unique_id/) — entity ID stability and customization persistence)

r[ent.id-built-in] For components with a device-unique identifier in their MQTT config (serial number, MAC, UUID), the integration MUST use that identifier as the stable base for entity unique_ids.

> **Why:** Device-unique identifiers are immutable across slot reassignment. A PV inverter that moves from pv/1 to pv/2 after reconfiguration retains its serial number, so entity history stays connected.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — `get/serial_number` topic)

r[ent.id-generic] For generic MQTT components without a device-unique identifier, the integration MUST use the component's name from the OpenWB2 config as the stable base for entity unique_ids, provided the name is unique among components of the same type.

> **Why:** Generic MQTT components (the ones this integration forwards data for) typically don't have serial numbers published in their config. The user-chosen name in OpenWB2 is the most meaningful and stable identifier available. Using it keeps entity IDs human-readable and descriptive.
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — unique_id can be any stable string)

r[ent.id-collision] If two components of the same type share the same name, the integration MUST append the wallbox sequential ID to disambiguate.

> **Why:** OpenWB2 allows duplicate component names. Without disambiguation, two components would map to the same entity unique_id, causing a conflict. Appending the sequential ID as a fallback ensures uniqueness while preserving the human-readable name in the common case.
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — unique_id must be unique per integration)

r[ent.id-persist] The integration MUST persist the mapping between wallbox component identifiers and HA entity unique_ids across restarts.

> **Why:** If the mapping is not persisted, a restart could cause the integration to create new entities with different unique_ids, breaking automations and disconnecting history. The mapping must survive restarts to maintain entity identity continuity.
> ([HA Entity Registry](https://developers.home-assistant.io/docs/entity_registry_index/) — entity registry persists across restarts)
> ([HA FAQ unique_id](https://www.home-assistant.io/faq/unique_id/) — unique_id cannot be changed after creation)

### Error Handling

r[err.mqtt] The integration MUST raise ConfigEntryNotReady on MQTT connection failure.

> **Why:** ConfigEntryNotReady tells HA to retry setup later rather than permanently failing. This handles transient issues (wallbox powered off, network temporarily down) gracefully — the integration will automatically recover when the broker becomes available again.
> ([HA ConfigEntryNotReady](https://developers.home-assistant.io/docs/integration_setup_failures/) — automatic retry with exponential backoff)

r[err.timeout] The integration MUST handle MQTT connection timeouts gracefully.

> **Why:** A hung MQTT connection (broker accepts TCP but never responds to CONNECT) would block HA startup indefinitely. Timeout handling ensures the integration fails fast and retries, keeping HA responsive.
> ([HA ConfigEntryNotReady](https://developers.home-assistant.io/docs/integration_setup_failures/) — timeout exception handling)
> ([paho-mqtt connect](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html) — `connect()` with `keepalive` parameter)

r[err.reauth] The integration MUST support reauthentication for MQTT credentials.

> **Why:** If a user changes their MQTT password, the integration should allow credential updates without removing and re-adding the config entry. This preserves entity IDs, automations, and dashboards that reference the integration's entities.
> ([HA ConfigEntryAuthFailed](https://developers.home-assistant.io/docs/integration_setup_failures/) — reauthentication flow)

### Quality

r[qual.logging] The integration MUST use proper logging (not print statements).

> **Why:** `print()` output goes to stdout, is not captured by the HA logging system, and cannot be filtered by level or module. Proper logging via `_LOGGER` ensures debug messages are suppressed by default, errors are captured in logs, and users can enable per-component debug logging when troubleshooting.

r[qual.async] The integration MUST use async operations for MQTT communication.

> **Why:** HA's event loop must not be blocked by I/O operations. While paho-mqtt uses a background thread for its network loop, the integration's interface with HA (event callbacks, state updates) must be fully async to avoid blocking other integrations and HA core services.
> ([paho-mqtt threading](https://eclipse.dev/paho/files/paho.mqtt.python/html/) — `loop_start()` runs a background thread)

r[qual.typing] The integration MUST have complete type annotations.

> **Why:** Type annotations enable static analysis with mypy, catch bugs at development time, improve IDE autocompletion, and serve as documentation. HA targets platinum quality scale which requires strict typing.

r[qual.test] The integration MUST have test coverage for core functionality.

> **Why:** Tests ensure the integration works correctly across changes, catch regressions, and document expected behavior. MQTT-based integrations are particularly prone to race conditions and connection lifecycle issues that only surface under specific timing conditions — tests with mocked MQTT can verify these scenarios deterministically.

### Scope

r[scope.mqtt-only] State forwarding MUST only be configurable for entities whose source component publishes data via MQTT to Home Assistant.

> **Why:** Not all energy data in HA originates from MQTT. Some comes from HTTP APIs, Modbus, cloud services, or direct integrations. This integration forwards HA entity states to the wallbox via MQTT — if the wallbox can natively read a component via Modbus or HTTP, the user should use that instead (r[scope.native-prefer]). Forwarding non-MQTT data would create a mismatch between what the wallbox expects and what it receives, since the wallbox MQTT API is designed for specific data formats from MQTT-connected devices.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — MQTT bridge mode)

r[scope.native-prefer] Users SHOULD prefer the OpenWB2's built-in component support over this integration when the wallbox natively supports the component.

> **Why:** The wallbox firmware has direct drivers for many common inverters and batteries (e.g., via Modbus TCP or vendor-specific protocols). These native integrations are maintained by the wallbox vendor, support firmware-specific features, and do not depend on HA being online. Using this integration when native support exists adds an unnecessary dependency and a potential point of failure. This integration is intended for components the wallbox cannot natively communicate with.
> ([OpenWB2 simpleAPI](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.1.9%3Asimpleapi) — built-in data sources)

### Data Source Mapping

This section explains how users configure which Home Assistant sensor entity provides the state for each forwarded data point, and how this works when components are discovered dynamically.

#### The Problem

The wallbox publishes PV inverters, batteries, and vehicles via MQTT discovery (r[disc.device], r[disc.component], r[disc.vehicle]). Each component has one or more data points (power, energy, SOC) that need to be forwarded. But the integration does not know which HA sensor entity holds the corresponding data — that is a user decision. A PV inverter discovered as `pv/1` might map to `sensor.solar_power` in one installation and `sensor.pv_inverter_ac_power` in another.

This mapping must be:
1. **Collected from the user** — the integration cannot infer it
2. **Stored persistently** — it survives restarts (r[ent.id-persist])
3. **Updated dynamically** — when new components appear (r[ent.dynamic]), the user must be able to add mappings without reconfiguring the entire integration

#### Storage Model

The config entry stores two categories of data:

- **Connection data** (`config_entry.data`): MQTT host, port, credentials (r[cfg.host], r[cfg.port], r[cfg.auth]). Collected once during the initial config flow (r[cfg.setup]). Rarely changes.
- **Entity mappings** (`config_entry.options`): A dictionary mapping each discovered component and its data points to HA entity IDs. Updated whenever components are added or removed.

Example structure of `config_entry.options`:

```python
{
    "pv": {
        "1": {
            "power": "sensor.solar_power",
            "energy": "sensor.solar_energy_exported",
        }
    },
    "bat": {
        "1": {
            "power": "sensor.battery_power",
            "soc": "sensor.battery_soc",
            "imported": "sensor.battery_imported",
            "exported": "sensor.battery_exported",
        }
    },
    "vehicle": {
        "1": {
            "soc": "sensor.car_soc",
        }
    }
}
```

#### Flow for Initial Setup

1. User runs the config flow (r[cfg.setup]) — enters MQTT connection details (r[cfg.host], r[cfg.port], r[cfg.auth])
2. Integration tests connectivity (r[cfg.test]) and connects to the broker (r[mqtt.connect])
3. Integration subscribes to discovery topics (r[disc.device], r[disc.component], r[disc.vehicle]) and waits for config messages (with a timeout)
4. Integration detects PV (r[disc.pv]), battery (r[disc.bat]), and vehicle SOC (r[disc.vehicle.soc]) components
5. Integration presents a list of discovered components and their data points
6. For each data point, the user selects the HA sensor entity that provides the source state (r[scope.mqtt-only])
7. Integration determines entity unique_ids based on component identifiers (r[ent.id-source], r[ent.id-built-in], r[ent.id-generic], r[ent.id-collision])
8. Integration stores the mappings in `config_entry.options` (r[ent.id-persist]) and creates sensor entities (r[sen.pv], r[sen.bat], r[sen.vehicle])
9. Integration subscribes to HA state change events for configured entities (r[fwd.event]) and begins forwarding (r[fwd.pv.power], r[fwd.bat.power], etc.)

#### Flow for Dynamic Discovery

When a new component appears via MQTT after initial setup:

1. Integration receives the component config message
2. Integration stores the component in its internal registry
3. Integration creates a repair issue (r[disc.notify]) with a direct action to the options flow (r[disc.actionable])
4. User opens the integration options flow
5. Options flow shows the new component with unconfigured data points
6. User maps each data point to an HA entity (r[scope.mqtt-only])
7. Integration determines entity unique_ids (r[ent.id-source], r[ent.id-generic], r[ent.id-collision])
8. Integration updates `config_entry.options` (r[ent.id-persist]) and creates the sensor entities (r[sen.pv], r[sen.bat], r[sen.vehicle])
9. Integration subscribes to HA state change events (r[fwd.event]) and begins forwarding

This approach avoids automatic forwarding of unknown components — the user explicitly opts in to each data source, which prevents accidental forwarding of wrong data.

#### Options Flow UI

The options flow presents a structured form grouped by component type:

- **PV Inverters**: Each discovered PV inverter shows fields for `power` and `energy`, each with an entity selector filtered to `sensor` entities
- **Batteries**: Each discovered battery shows fields for `power`, `soc`, `imported`, and `exported`
- **Vehicles**: Each discovered vehicle shows a field for `soc`

The entity selectors use HA's `EntitySelector` with `domain: sensor` to present a searchable dropdown of all available sensor entities. The user picks the matching entity for each data point.

After the user selects an entity, the integration validates its `unit_of_measurement` against the expected unit for that data type (r[cfg.unit.validate]). If the unit is unsupported, a per-field error is shown (r[cfg.unit.error]) and the user is prompted to create a template helper entity to perform the conversion manually.

#### Removal

When a component disappears from MQTT discovery (e.g., a PV inverter is decommissioned):

1. Integration detects the component is no longer published
2. Integration creates a repair issue (r[disc.removal-notify]) with a direct action to remove the mapping (r[disc.removal-actionable])
3. User can either re-add the component or remove its mapping via options flow
4. Integration removes the sensor entities (r[ent.remove]) and cleans up the mapping

### Dynamic Discovery Notifications

r[disc.notify] The integration MUST create a repair issue when a new MQTT-forwarded component is discovered that has no data source mapping configured. The notification MUST NOT trigger for components that the wallbox natively supports.

> **Why:** Natively supported components are already useful — the wallbox reads from them directly via Modbus or HTTP and does not need HA data forwarded. Only MQTT-forwarded components (components the wallbox cannot read natively) require this integration to forward HA entity states. Notifying about natively supported components would confuse users into configuring unnecessary forwarding and could create data conflicts where the wallbox receives the same data from two sources.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — natively supported vs. MQTT components)
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — `ir.async_create_issue`)

r[disc.notify-unconfigured] When the notification triggers, it MUST include all MQTT-forwarded components that have at least one unconfigured data point.

> **Why:** A component may be partially configured — some data points mapped, others not. The notification should surface all incomplete configurations so the user can finish setup in one pass rather than being notified repeatedly for each individual data point.

r[disc.actionable] The repair issue MUST provide a direct action that opens the integration options flow.

> **Why:** Requiring the user to navigate to Settings > Devices & Services > OpenWB > Configure manually is friction that reduces the likelihood of completing setup. A one-click action from the repair notification drops the user directly into the options flow where they can configure the new component.
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — actionable repair issues with `is_fixable`)

r[disc.removal-notify] The integration MUST create a repair issue when a previously configured MQTT-forwarded component disappears from MQTT discovery.

> **Why:** If a PV inverter or battery is decommissioned or goes offline permanently, its sensor entities will show stale data. A repair issue alerts the user so they can remove the mapping and clean up stale entities (r[ent.remove]), preventing confusion in dashboards and automations. Natively supported components do not need removal notifications because this integration does not manage their data flow.
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — informational repair issues)

r[disc.removal-actionable] The removal repair issue MUST provide a direct action that opens the options flow with the stale component preselected for removal.

> **Why:** Similar to the addition flow, reducing navigation friction ensures users actually clean up stale configurations rather than leaving them indefinitely, which would degrade data quality and UI clarity.
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — `RepairsFlow` for automatic repair)

### Firmware Compatibility

r[fw.docs] The integration MUST document known-compatible OpenWB2 firmware versions in its README and manifest.

> **Why:** Users need to verify firmware compatibility before installation. Without clear documentation, users with unsupported firmware may install the integration, encounter failures, and waste time troubleshooting. A visible compatibility list sets expectations and reduces support burden.
> ([OpenWB2 simpleAPI](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.1.9%3Asimpleapi) — API available from firmware 2.1.9)
> ([openWB2mqtt](https://github.com/a529987659852/openwb2mqtt) — firmware compatibility notes)

r[fw.detect] The integration MUST read the firmware version from the wallbox's MQTT config topic (if published) during setup.

> **Why:** Automatic detection allows the integration to warn users proactively about incompatible firmware rather than failing silently with cryptic MQTT errors. The wallbox publishes system information including firmware version on its config topics.
> ([OpenWB2 MQTT API](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) — `get/version` topics)

r[fw.warn] The integration MUST create a repair issue if the detected firmware version is not in the known-compatible list.

> **Why:** A warning gives users clear feedback that their firmware may cause issues, while still allowing them to proceed if they choose. Blocking setup entirely would be too aggressive — the integration may work on untested versions.
> ([HA Repair Issues](https://developers.home-assistant.io/docs/core/platform/repairs/) — firmware version check example)
> ([openWB2mqtt](https://github.com/a529987659852/openwb2mqtt/issues/51) — firmware compatibility issues in practice)

r[fw.update] The known-compatible firmware list MUST be maintained independently of the integration code, so it can be updated without a full integration release.

> **Why:** New wallbox firmware releases are frequent. Updating a compatibility list should not require users to update the entire integration. The list can live in a documentation file or a remotely updatable source.

### Distribution

r[hacs.metadata] The integration MUST include a `hacs.json` file with required HACS metadata.

> **Why:** The integration is distributed via HACS (Home Assistant Community Store). HACS requires a `hacs.json` file with at least a `name` field to identify the integration in the HACS store. The `render_readme` flag tells HACS to display the README.md as the integration's documentation page.
> ([HACS Integration Publishing](https://hacs.xyz/docs/publish/integration/))

---

### Open: Unit of Measurement

> **Resolved.** The open questions about unit conversion have been answered
> through codebase exploration and design analysis:
>
> 1. **Can we detect unit mismatches automatically?** Yes. HA entities
>    expose `unit_of_measurement` in their state attributes, which is
>    reliable and standardized across all sensor entities.
> 2. **How fixed are the wallbox's unit requirements?** The wallbox
>    expects W for power topics, Wh for energy topics, and % for SOC
>    topics. These are documented in the MQTT API and are immutable.
> 3. **Does HA provide a UI mechanism for users to configure manual
>    computation?** Yes. Template helper entities can perform arbitrary
>    unit conversions. Users can create a template entity that converts
>    their source entity's value to the expected unit, then map that
>    template entity in the options flow.
> 4. **Can we display generated conversions in the same UI interface?**
>    The options flow shows per-field errors when a unit mismatch is
>    detected, guiding the user to create a template helper. The sensor
>    entity's `native_value` applies the same conversion as the MQTT
>    publish, ensuring consistency between HA and the wallbox.
>
> Requirements addressing this topic: `r[fwd.unit.*]`, `r[cfg.unit.*]`,
> `r[sen.unit.*]`.
>
> No open questions remain about unit conversion at this time.

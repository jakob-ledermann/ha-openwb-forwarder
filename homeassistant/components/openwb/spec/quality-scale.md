# OpenWB Integration Quality Scale Requirements

This file tracks quality scale requirements for bronze and silver tiers. Requirements are prefixed with `qs.` to distinguish them from design requirements in `design.md`.

## 🥉 Bronze

r[qs.config-flow] The integration MUST be configurable via the UI.

> **Why:** UI-based configuration is the standard for HA integrations. Users should not need to edit YAML files.
> Covers: r[cfg.setup]

r[qs.config-flow-test-coverage] The integration MUST have full test coverage for the config flow.

> **Why:** Config flows are the primary user interaction point. Test coverage ensures they work correctly across all error paths and edge cases.

r[qs.test-before-configure] The integration MUST test the connection in the config flow before creating the config entry.

> **Why:** Prevents creating entries that will immediately fail. Gives users immediate feedback about misconfiguration.
> Covers: r[cfg.test]

r[qs.test-before-setup] The integration MUST check during initialization if it can set up correctly.

> **Why:** Prevents silent failures at startup. If the integration cannot connect to the wallbox, it should raise ConfigEntryNotReady rather than partially initializing.
> Covers: r[err.mqtt]

r[qs.unique-config-entry] The integration MUST prevent duplicate config entries for the same device or service.

> **Why:** Duplicate entries cause duplicate entities, wasted resources, and confusing behavior.
> Covers: r[cfg.unique]

r[qs.entity-unique-id] All entities MUST have a unique ID.

> **Why:** Unique IDs enable entity customization, prevent duplication across restarts, and allow the entity registry to track entities.
> Covers: r[sen.unique], r[ent.id-source], r[ent.id-built-in], r[ent.id-generic], r[ent.id-collision]

r[qs.has-entity-name] All entities MUST use `has_entity_name = True`.

> **Why:** Ensures entities are named consistently with their parent device, improving UI clarity and enabling proper device grouping.

r[qs.entity-event-setup] Entity events MUST be subscribed in the correct lifecycle methods.

> **Why:** Subscribing to events too early (before the entity is ready) or too late (after events have fired) causes missed updates or errors. Events must be subscribed in `async_added_to_hass` and unsubscribed in `async_will_remove_from_hass`.

r[qs.runtime-data] The integration MUST use `ConfigEntry.runtime_data` to store runtime data.

> **Why:** `runtime_data` is the HA-recommended way to store integration-specific data on the config entry. It provides type safety and automatic cleanup on unload.

r[qs.common-modules] The integration MUST place common patterns in common modules.

> **Why:** Shared logic (MQTT connection, entity base classes, constants) should be in dedicated modules rather than duplicated across files. Improves maintainability and consistency.

r[qs.dependency-transparency] All dependencies MUST be declared and transparent.

> **Why:** Users and reviewers should be able to see what external packages the integration requires. Undeclared dependencies cause installation failures and security concerns.

r[qs.brands] The integration MUST have branding assets available.

> **Why:** Branding assets (icons, logos) are shown in the HA UI when users search for and configure the integration.

r[qs.docs-high-level-description] The documentation MUST include a high-level description of the integration.

> **Why:** Users need to understand what the integration does before installing it. A clear description helps users decide if the integration meets their needs.

r[qs.docs-installation-instructions] The documentation MUST provide step-by-step installation instructions.

> **Why:** Users need clear instructions to install the integration correctly, including any prerequisites (MQTT broker access, firmware version).

r[qs.docs-removal-instructions] The documentation MUST provide removal instructions.

> **Why:** Users need to know how to cleanly remove the integration without leaving orphaned entities or configuration.

r[qs.docs-actions] The documentation MUST describe provided service actions (if any).

> **Why:** Service actions are a public API. Users need documentation to use them correctly.
> Not applicable: This integration does not expose service actions.

r[qs.docs-triggers] The documentation MUST describe provided triggers (if any).

> **Why:** Triggers are a public API. Users need documentation to use them correctly.
> Not applicable: This integration does not expose triggers.

r[qs.docs-conditions] The documentation MUST describe provided conditions (if any).

> **Why:** Conditions are a public API. Users need documentation to use them correctly.
> Not applicable: This integration does not expose conditions.

r[qs.action-setup] Service actions MUST be registered in `async_setup`.

> **Why:** Registering actions in `async_setup` ensures they are available as soon as the integration loads.
> Not applicable: This integration does not expose service actions.

r[qs.appropriate-polling] If the integration polls, it MUST use an appropriate polling interval.

> **Why:** Polling too frequently wastes resources; polling too infrequently causes stale data. The interval should match the data update rate of the source.
> Not applicable: This integration uses push-based forwarding (r[fwd.event]), not polling.

## 🥈 Silver

> **Note:** Silver requirements are optional for the initial release. They are tracked here as future goals. The integration targets bronze quality scale for the first version.


r[qs.config-entry-unloading] The integration MUST support config entry unloading.

> **Why:** Proper unload ensures all resources (MQTT connections, event listeners) are released. Without it, the integration cannot be reloaded and may leak memory.
> Covers: r[ent.cleanup]

r[qs.reauthentication-flow] The integration MUST support reauthentication via the UI.

> **Why:** If MQTT credentials change, the user should be able to update them without removing and re-adding the config entry. This preserves entity IDs and automations.
> Covers: r[err.reauth]

r[qs.integration-owner] The integration MUST have an active integration owner.

> **Why:** An active owner ensures the integration is maintained, bugs are fixed, and compatibility with new HA versions is ensured.

r[qs.test-coverage] The integration MUST have above 95% test coverage for all integration modules.

> **Why:** High test coverage ensures the integration works correctly across changes and catches regressions early.

r[qs.entity-unavailable] Entities MUST be marked unavailable when appropriate.

> **Why:** Entities should show as unavailable when the source data is stale or the MQTT connection is lost. This prevents users from making decisions based on outdated data.

r[qs.log-when-unavailable] The integration MUST log once when a device becomes unavailable and once when it reconnects.

> **Why:** Excessive logging when a device is offline fills logs and obscures useful information. Logging only on state transitions provides clear visibility.

r[qs.parallel-updates] The integration MUST specify the number of parallel updates.

> **Why:** Controlling parallel updates prevents overwhelming the MQTT broker or the wallbox with too many simultaneous messages.

r[qs.action-exceptions] Service actions MUST raise exceptions when encountering failures.

> **Why:** Silent failures make debugging difficult. Exceptions provide clear error messages and enable proper error handling in automations.
> Not applicable: This integration does not expose service actions.

r[qs.docs-configuration-parameters] The documentation MUST describe all integration configuration options.

> **Why:** Users need to understand what each configuration option does to configure the integration correctly.

r[qs.docs-installation-parameters] The documentation MUST describe all integration installation parameters.

> **Why:** Users need to know what parameters are required vs optional, and what values are valid.

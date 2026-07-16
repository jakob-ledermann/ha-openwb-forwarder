"""The openwb integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant, callback, Event
from homeassistant.helpers.event import async_track_state_change_event

from .hub import Hub, OpenWBConfigEntry

# r[qs.common-modules]
_PLATFORMS: list[Platform] = [Platform.SENSOR]


# r[cfg.setup] r[qs.runtime-data]
async def async_setup_entry(hass: HomeAssistant, entry: OpenWBConfigEntry) -> bool:
    """Set up openwb from a config entry."""
    hub_instance = Hub(hass, entry)
    await hub_instance.async_setup()
    entry.runtime_data = hub_instance

    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)

    tracked_entities: set[str] = set()

    @callback
    def _update_tracked_entities() -> None:
        """Rebuild the set of tracked entity IDs from all components."""
        tracked_entities.clear()
        for component in hub_instance.components.values():
            for entity_id in component.data_points.values():
                if entity_id is not None:
                    tracked_entities.add(entity_id)

    # r[fwd.event]
    @callback
    def _state_publisher(evt: Event) -> None:
        """Publish the state of an entity to the MQTT broker."""
        entity_id = evt.data["entity_id"]
        new_state = evt.data["new_state"]
        if new_state is None:
            return
        # r[fwd.filter]
        if entity_id not in tracked_entities:
            return
        hub_instance.publish_state(entity_id, new_state.state)

    unsub_listener = async_track_state_change_event(
        hass, tracked_entities, _state_publisher
    )

    @callback
    def _ha_stopping(_: Event) -> None:
        unsub_listener()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _ha_stopping)
    entry.async_on_unload(unsub_listener)

    return True


# r[ent.cleanup] r[qs.config-entry-unloading]
async def async_unload_entry(hass: HomeAssistant, entry: OpenWBConfigEntry) -> bool:
    """Unload a config entry."""
    await entry.runtime_data.async_unload()
    return await hass.config_entries.async_unload_platforms(entry, _PLATFORMS)

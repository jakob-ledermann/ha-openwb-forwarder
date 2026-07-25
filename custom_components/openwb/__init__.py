"""The openwb integration."""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_STATE_CHANGED, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import EventStateChangedData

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

    # r[fwd.event] r[fwd.unit.detect]
    @callback
    def _state_publisher(evt: Event[EventStateChangedData]) -> None:
        """Publish the state of an entity to the MQTT broker."""
        entity_id = evt.data["entity_id"]
        new_state = evt.data["new_state"]
        if new_state is None:
            return
        # r[fwd.filter]
        for component in hub_instance.components.values():
            if entity_id in component.data_points.values():
                unit = new_state.attributes.get("unit_of_measurement")
                hub_instance.publish_state(entity_id, new_state.state, unit)
                return

    unsub_listener = hass.bus.async_listen(EVENT_STATE_CHANGED, _state_publisher)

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

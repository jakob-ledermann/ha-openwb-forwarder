"""Sensor platform for OpenWB integration."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import (
    DATA_ENTITY_PLATFORM,
    AddConfigEntryEntitiesCallback,
)
from homeassistant.helpers.event import (
    EventStateChangedData,
    async_track_state_change_event,
)

from .const import DOMAIN, get_conversion_factor
from .hub import (
    SIGNAL_COMPONENT_DISCOVERED,
    SIGNAL_COMPONENT_REMOVED,
    ForwardedComponent,
    Hub,
    OpenWBConfigEntry,
)

# r[qs.parallel-updates]
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class OpenWBSensorEntityDescription(SensorEntityDescription):
    """Describe an OpenWB sensor entity."""

    value_fn: Callable[[str], float | None]


def _parse_numeric_state(state: str) -> float | None:
    """Parse a numeric state, returning None for non-numeric values."""
    if state in ("unavailable", "unknown", "none"):
        return None
    try:
        return float(state)
    except ValueError, TypeError:
        return None


# r[sen.pv] r[sen.unit]
PV_SENSOR_DESCRIPTIONS: tuple[OpenWBSensorEntityDescription, ...] = (
    OpenWBSensorEntityDescription(
        key="power",
        translation_key="pv_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_parse_numeric_state,
    ),
    OpenWBSensorEntityDescription(
        key="exported",
        translation_key="pv_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=_parse_numeric_state,
    ),
)

# r[sen.bat] r[sen.unit]
BAT_SENSOR_DESCRIPTIONS: tuple[OpenWBSensorEntityDescription, ...] = (
    OpenWBSensorEntityDescription(
        key="power",
        translation_key="bat_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_parse_numeric_state,
    ),
    OpenWBSensorEntityDescription(
        key="soc",
        translation_key="bat_soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_parse_numeric_state,
    ),
    OpenWBSensorEntityDescription(
        key="imported",
        translation_key="bat_imported",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=_parse_numeric_state,
    ),
    OpenWBSensorEntityDescription(
        key="exported",
        translation_key="bat_exported",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=_parse_numeric_state,
    ),
)

# r[sen.vehicle] r[sen.unit]
VEHICLE_SENSOR_DESCRIPTIONS: tuple[OpenWBSensorEntityDescription, ...] = (
    OpenWBSensorEntityDescription(
        key="soc",
        translation_key="vehicle_soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_parse_numeric_state,
    ),
)

SENSOR_DESCRIPTIONS_BY_TYPE: dict[str, tuple[OpenWBSensorEntityDescription, ...]] = {
    "pv": PV_SENSOR_DESCRIPTIONS,
    "bat": BAT_SENSOR_DESCRIPTIONS,
    "vehicle": VEHICLE_SENSOR_DESCRIPTIONS,
}


# r[qs.entity-event-setup]
async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenWBConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up OpenWB sensor entities from a config entry."""
    hub = entry.runtime_data

    def _create_entities_for_component(comp_key: str) -> None:
        """Dispatch to async entity creation."""
        component = hub.components.get(comp_key)
        if component is None:
            return
        descriptions = SENSOR_DESCRIPTIONS_BY_TYPE.get(component.component_type, ())
        topic_keys = {k.split("/")[-1] for k in component.data_points}
        entities = [
            OpenWBSensor(
                hub=hub,
                component_key=comp_key,
                component=component,
                description=description,
            )
            for description in descriptions
            if description.key in topic_keys
        ]
        if entities:
            hass.loop.call_soon_threadsafe(async_add_entities, entities)

    entities: list[OpenWBSensor] = []
    for component_key, component in hub.components.items():
        descriptions = SENSOR_DESCRIPTIONS_BY_TYPE.get(component.component_type, ())
        topic_keys = {k.split("/")[-1] for k in component.data_points}
        entities.extend(
            OpenWBSensor(
                hub=hub,
                component_key=component_key,
                component=component,
                description=description,
            )
            for description in descriptions
            if description.key in topic_keys
        )

    if entities:
        async_add_entities(entities)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass, SIGNAL_COMPONENT_DISCOVERED, _create_entities_for_component
        )
    )

    def _remove_entities_for_component(comp_key: str) -> None:
        """Remove entities for a removed component."""
        for platforms in hass.data[DATA_ENTITY_PLATFORM].values():
            for p in platforms:
                for eid in list(p.entities):
                    entity = p.entities[eid]
                    if getattr(entity, "_component_key", None) == comp_key:
                        del p.entities[eid]

    entry.async_on_unload(
        async_dispatcher_connect(
            hass, SIGNAL_COMPONENT_REMOVED, _remove_entities_for_component
        )
    )


# r[qs.has-entity-name]
class OpenWBSensor(SensorEntity):
    """Representation of an OpenWB sensor entity."""

    _attr_has_entity_name = True
    entity_description: OpenWBSensorEntityDescription

    def __init__(
        self,
        hub: Hub,
        component_key: str,
        component: ForwardedComponent,
        description: OpenWBSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        self.hub = hub
        self._component_key = component_key
        self.entity_description = description

        # r[sen.unique] r[qs.entity-unique-id] r[ent.id-source]
        self._attr_unique_id = (
            f"{component.component_type}_{component.stable_id}_{description.key}"
        )
        self._attr_translation_placeholders = {
            "name": component.name,
        }

        # r[sen.device]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, component_key)},
            name=f"OpenWB {component.component_type.title()} {component.component_id}",
            manufacturer="OpenWB",
            entry_type=DeviceEntryType.SERVICE,
        )

    # r[qs.entity-unavailable] r[sen.unit.avail]
    @override
    @property
    def available(self) -> bool:
        """Return True if the source entity is available."""
        topic = self._get_mqtt_topic()
        if topic is None:
            return False

        component = self.hub.components.get(self._component_key)
        if component is None:
            return False

        entity_id = component.data_points.get(topic)
        if entity_id is None:
            return False

        state = self.hass.states.get(entity_id)
        if state is None:
            return False
        if state.state == "unavailable":
            return False

        # Check unit validity
        unit = state.attributes.get("unit_of_measurement")
        data_type = topic.split("/")[-1]
        factor = get_conversion_factor(unit, data_type)
        if factor is None:
            return False

        return True

    # r[sen.unit.convert]
    @override
    @property
    def native_value(self) -> float | None:
        """Return the native value of the sensor."""
        topic = self._get_mqtt_topic()
        if topic is None:
            return None

        component = self.hub.components.get(self._component_key)
        if component is None:
            return None

        entity_id = component.data_points.get(topic)
        if entity_id is None:
            return None

        state = self.hass.states.get(entity_id)
        if state is None:
            return None

        value = self.entity_description.value_fn(state.state)
        if value is None:
            return None

        # Apply unit conversion
        unit = state.attributes.get("unit_of_measurement")
        data_type = topic.split("/")[-1]
        factor = get_conversion_factor(unit, data_type)
        if factor is None:
            return None

        return round(value * factor, 4)

    def _get_mqtt_topic(self) -> str | None:
        """Get the MQTT topic for this sensor's data point."""
        component = self.hub.components.get(self._component_key)
        if component is None:
            return None
        for topic in component.data_points:
            if topic.endswith(f"/{self.entity_description.key}"):
                return topic
        return None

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

    def _get_tracked_entity_ids(self) -> list[str]:
        """Get the entity IDs this sensor depends on."""
        component = self.hub.components.get(self._component_key)
        if component is None:
            return []
        return [
            entity_id
            for topic, entity_id in component.data_points.items()
            if topic.endswith(f"/{self.entity_description.key}") and entity_id
        ]

    # r[qs.entity-event-setup]
    @override
    async def async_will_remove_from_hass(self) -> None:
        """Unsubscribe from state change events."""
        # Cleanup is handled by async_on_remove callbacks

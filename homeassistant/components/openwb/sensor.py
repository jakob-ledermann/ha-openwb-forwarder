"""Sensor platform for OpenWB integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfLength, UnitOfPower, PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .hub import Hub, OpenWBConfigEntry

DOMAIN = "openwb"


@dataclass(frozen=True, kw_only=True)
class OpenWBSensorEntityDescription(SensorEntityDescription):
    """Describe an OpenWB sensor entity."""

    value_fn: Callable[[str], float | None]


# r[sen.pv] r[sen.unit]
PV_SENSOR_DESCRIPTIONS: tuple[OpenWBSensorEntityDescription, ...] = (
    OpenWBSensorEntityDescription(
        key="power",
        translation_key="pv_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
    ),
    OpenWBSensorEntityDescription(
        key="exported",
        translation_key="pv_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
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
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
    ),
    OpenWBSensorEntityDescription(
        key="soc",
        translation_key="bat_soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
    ),
    OpenWBSensorEntityDescription(
        key="imported",
        translation_key="bat_imported",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
    ),
    OpenWBSensorEntityDescription(
        key="exported",
        translation_key="bat_exported",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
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
        value_fn=lambda state: float(state) if state not in ("unavailable", "unknown") else None,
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
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up OpenWB sensor entities from a config entry."""
    hub = entry.runtime_data

    entities: list[OpenWBSensor] = []
    for component_id, component in hub.components.items():
        descriptions = SENSOR_DESCRIPTIONS_BY_TYPE.get(component.component_type, ())
        for description in descriptions:
            if description.key in (k.split("/")[-1] for k in component.data_points.keys()):
                entities.append(
                    OpenWBSensor(
                        hub=hub,
                        component_id=component_id,
                        component_name=component.name,
                        component_type=component.component_type,
                        description=description,
                    )
                )

    async_add_entities(entities)


# r[qs.has-entity-name]
class OpenWBSensor(SensorEntity):
    """Representation of an OpenWB sensor entity."""

    _attr_has_entity_name = True
    entity_description: OpenWBSensorEntityDescription

    def __init__(
        self,
        hub: Hub,
        component_id: str,
        component_name: str,
        component_type: str,
        description: OpenWBSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        self.hub = hub
        self._component_id = component_id
        self.entity_description = description

        # r[sen.unique] r[qs.entity-unique-id]
        self._attr_unique_id = f"openwb_{component_type}_{component_id}_{description.key}"
        self._attr_translation_placeholders = {
            "name": component_name,
        }

        # r[sen.device]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{component_type}_{component_id}")},
            name=f"OpenWB {component_type.title()} {component_id}",
            manufacturer="OpenWB",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> float | None:
        """Return the native value of the sensor."""
        topic = self._get_mqtt_topic()
        if topic is None:
            return None

        for component in self.hub.components.values():
            if self._component_id in component.data_points:
                for mapped_topic, entity_id in component.data_points.items():
                    if mapped_topic == topic and entity_id is not None:
                        state = self.hass.states.get(entity_id)
                        if state is not None:
                            return self.entity_description.value_fn(state.state)
        return None

    def _get_mqtt_topic(self) -> str | None:
        """Get the MQTT topic for this sensor's data point."""
        for component in self.hub.components.values():
            if self._component_id in component.data_points:
                for topic in component.data_points.keys():
                    if topic.endswith(f"/{self.entity_description.key}"):
                        return topic
        return None

    # r[qs.entity-event-setup]
    async def async_added_to_hass(self) -> None:
        """Register for state change events."""
        entity_ids = self._get_tracked_entity_ids()
        if entity_ids:

            @callback
            def _handle_state_change(event: Event) -> None:
                self.async_write_ha_state()

            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, entity_ids, _handle_state_change
                )
            )

    def _get_tracked_entity_ids(self) -> list[str]:
        """Get the entity IDs this sensor depends on."""
        entity_ids: list[str] = []
        for component in self.hub.components.values():
            if self._component_id in component.data_points:
                for topic, entity_id in component.data_points.items():
                    if topic.endswith(f"/{self.entity_description.key}") and entity_id:
                        entity_ids.append(entity_id)
        return entity_ids

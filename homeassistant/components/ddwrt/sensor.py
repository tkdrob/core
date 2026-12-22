"""Sensors for the DD-WRT integration."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import override

from aioddwrt import (
    Client,
    HardwareSensor,
    Interface,
    InterfaceKind,
    RouterData,
    SensorUnit,
)

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfDataRate,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfInformation,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .const import CONF_CLIENT_SENSORS, CONTEXT_CHANNELS
from .coordinator import DdWrtConfigEntry, DdWrtCoordinator
from .entity import DdWrtClientEntity, DdWrtEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class DdWrtSensorEntityDescription(SensorEntityDescription):
    """Description of a sensor of the router."""

    supported_fn: Callable[[RouterData], bool] = lambda _: True
    value_fn: Callable[[RouterData], StateType | datetime]


@dataclass(frozen=True, kw_only=True)
class DdWrtInterfaceSensorEntityDescription(SensorEntityDescription):
    """Description of a sensor of a network interface."""

    context: str | None = None
    supported_fn: Callable[[RouterData, Interface], bool] = lambda data, interface: True
    uses_traffic: bool = False
    value_fn: Callable[[RouterData, str], StateType]


@dataclass(frozen=True, kw_only=True)
class DdWrtClientSensorEntityDescription(SensorEntityDescription):
    """Description of a sensor of a client."""

    value_fn: Callable[[Client], StateType]


def _started_at(uptime: timedelta | None) -> datetime | None:
    """Return when something started."""
    return None if uptime is None else dt_util.utcnow() - uptime


SENSORS = (
    DdWrtSensorEntityDescription(
        key="uptime",
        device_class=SensorDeviceClass.UPTIME,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _started_at(data.system.uptime),
    ),
    DdWrtSensorEntityDescription(
        key="load_1m",
        translation_key="load_1m",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.system.load[0] if data.system.load else None,
    ),
    DdWrtSensorEntityDescription(
        key="load_5m",
        translation_key="load_5m",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.system.load[1] if data.system.load else None,
    ),
    DdWrtSensorEntityDescription(
        key="load_15m",
        translation_key="load_15m",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.system.load[2] if data.system.load else None,
    ),
    DdWrtSensorEntityDescription(
        key="memory_usage",
        translation_key="memory_usage",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.system.memory_usage,
    ),
    DdWrtSensorEntityDescription(
        key="nvram_usage",
        translation_key="nvram_usage",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.system.nvram_usage,
    ),
    DdWrtSensorEntityDescription(
        key="connections",
        translation_key="connections",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.system.connections,
    ),
    DdWrtSensorEntityDescription(
        key="clients",
        translation_key="clients",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.clients),
    ),
    DdWrtSensorEntityDescription(
        key="wan_ip_address",
        translation_key="wan_ip_address",
        entity_category=EntityCategory.DIAGNOSTIC,
        supported_fn=lambda data: data.wan.enabled,
        value_fn=lambda data: data.wan.ip_address,
    ),
    DdWrtSensorEntityDescription(
        key="wan_ipv6_address",
        translation_key="wan_ipv6_address",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        supported_fn=lambda data: data.wan.enabled,
        value_fn=lambda data: data.wan.ipv6_address,
    ),
    DdWrtSensorEntityDescription(
        key="wan_uptime",
        translation_key="wan_uptime",
        device_class=SensorDeviceClass.UPTIME,
        entity_category=EntityCategory.DIAGNOSTIC,
        supported_fn=lambda data: data.wan.enabled,
        value_fn=lambda data: _started_at(data.wan.uptime),
    ),
    DdWrtSensorEntityDescription(
        key="speed_test_download",
        translation_key="speed_test_download",
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        supported_fn=lambda data: data.wan.enabled and data.wan.speed_test is not None,
        value_fn=lambda data: (
            data.wan.speed_test.download if data.wan.speed_test else None
        ),
    ),
    DdWrtSensorEntityDescription(
        key="speed_test_upload",
        translation_key="speed_test_upload",
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        supported_fn=lambda data: data.wan.enabled and data.wan.speed_test is not None,
        value_fn=lambda data: (
            data.wan.speed_test.upload if data.wan.speed_test else None
        ),
    ),
    DdWrtSensorEntityDescription(
        key="speed_test_latency",
        translation_key="speed_test_latency",
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        supported_fn=lambda data: data.wan.enabled and data.wan.speed_test is not None,
        value_fn=lambda data: (
            data.wan.speed_test.latency if data.wan.speed_test else None
        ),
    ),
)

INTERFACE_SENSORS = (
    DdWrtInterfaceSensorEntityDescription(
        key="received",
        translation_key="interface_received",
        device_class=SensorDeviceClass.DATA_SIZE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        uses_traffic=True,
        value_fn=lambda data, ifname: (
            traffic.received if (traffic := data.traffic.get(ifname)) else None
        ),
    ),
    DdWrtInterfaceSensorEntityDescription(
        key="sent",
        translation_key="interface_sent",
        device_class=SensorDeviceClass.DATA_SIZE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        uses_traffic=True,
        value_fn=lambda data, ifname: (
            traffic.sent if (traffic := data.traffic.get(ifname)) else None
        ),
    ),
    DdWrtInterfaceSensorEntityDescription(
        key="clients",
        translation_key="interface_clients",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        supported_fn=lambda data, interface: interface.kind is InterfaceKind.WIRELESS,
        value_fn=lambda data, ifname: sum(
            client.interface == ifname for client in data.clients.values()
        ),
    ),
    DdWrtInterfaceSensorEntityDescription(
        key="channel",
        translation_key="interface_channel",
        context=CONTEXT_CHANNELS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        supported_fn=lambda data, interface: interface.ifname in data.channels,
        value_fn=lambda data, ifname: data.channels.get(ifname),
    ),
)

CLIENT_SENSORS = (
    DdWrtClientSensorEntityDescription(
        key="signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda client: client.signal,
    ),
    DdWrtClientSensorEntityDescription(
        key="downlink_rate",
        translation_key="downlink_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda client: client.tx_rate,
    ),
    DdWrtClientSensorEntityDescription(
        key="uplink_rate",
        translation_key="uplink_rate",
        device_class=SensorDeviceClass.DATA_RATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda client: client.rx_rate,
    ),
    DdWrtClientSensorEntityDescription(
        key="download",
        translation_key="download",
        device_class=SensorDeviceClass.DATA_SIZE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        value_fn=lambda client: client.download,
    ),
    DdWrtClientSensorEntityDescription(
        key="upload",
        translation_key="upload",
        device_class=SensorDeviceClass.DATA_SIZE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        suggested_unit_of_measurement=UnitOfInformation.MEGABYTES,
        value_fn=lambda client: client.upload,
    ),
)

HARDWARE_SENSOR_TYPES: dict[SensorUnit, tuple[SensorDeviceClass | None, str]] = {
    SensorUnit.CELSIUS: (SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS),
    SensorUnit.FAHRENHEIT: (
        SensorDeviceClass.TEMPERATURE,
        UnitOfTemperature.FAHRENHEIT,
    ),
    SensorUnit.MILLIAMPERE: (
        SensorDeviceClass.CURRENT,
        UnitOfElectricCurrent.MILLIAMPERE,
    ),
    SensorUnit.MILLIWATT: (SensorDeviceClass.POWER, UnitOfPower.MILLIWATT),
    SensorUnit.RPM: (None, REVOLUTIONS_PER_MINUTE),
    SensorUnit.VOLT: (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
}


def _interface_names(interfaces: tuple[Interface, ...]) -> dict[str, str]:
    """Return the names of the interfaces, which are the SSIDs of wireless ones.

    Interfaces which share an SSID, like the radios of a router often do, also get the
    name of the interface.
    """
    ssids = Counter(interface.ssid for interface in interfaces)
    return {
        interface.ifname: interface.name
        if interface.ssid is None
        else interface.ssid
        if ssids[interface.ssid] == 1
        else f"{interface.ssid} ({interface.name})"
        for interface in interfaces
    }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DdWrtConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    data = coordinator.data

    entities: list[SensorEntity] = [
        DdWrtSensor(coordinator, description)
        for description in SENSORS
        if description.supported_fn(data)
    ]
    names = _interface_names(data.info.interfaces)
    entities.extend(
        DdWrtInterfaceSensor(
            coordinator, description, interface, names[interface.ifname]
        )
        for interface in data.info.interfaces
        for description in INTERFACE_SENSORS
        if description.supported_fn(data, interface)
    )
    entities.extend(
        DdWrtHardwareSensor(coordinator, sensor) for sensor in data.system.sensors
    )
    async_add_entities(entities)

    if not entry.options.get(CONF_CLIENT_SENSORS, False):
        return

    @callback
    def async_add_client_sensors() -> None:
        """Add the sensors of new clients."""
        new = {
            (mac, description.key): DdWrtClientSensor(coordinator, description, mac)
            for mac, client in coordinator.data.clients.items()
            for description in CLIENT_SENSORS
            if (mac, description.key) not in coordinator.tracked_entities
            and description.value_fn(client) is not None
        }
        coordinator.tracked_entities |= new.keys()
        async_add_entities(new.values())

    async_add_client_sensors()
    entry.async_on_unload(coordinator.async_add_listener(async_add_client_sensors))


class DdWrtSensor(DdWrtEntity, SensorEntity):
    """Sensor of the router."""

    entity_description: DdWrtSensorEntityDescription

    @property
    @override
    def native_value(self) -> StateType | datetime:
        """Return the value of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data)


class DdWrtInterfaceSensor(DdWrtEntity, SensorEntity):
    """Sensor of a network interface."""

    entity_description: DdWrtInterfaceSensorEntityDescription

    def __init__(
        self,
        coordinator: DdWrtCoordinator,
        description: DdWrtInterfaceSensorEntityDescription,
        interface: Interface,
        name: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(
            coordinator,
            description,
            # The coordinator only reads what enabled entities need
            context=interface.ifname
            if description.uses_traffic
            else description.context,
            key=f"{interface.ifname}_{description.key}",
        )
        self._attr_translation_placeholders = {"interface": name}
        self._ifname = interface.ifname
        if description.uses_traffic and interface.kind is not InterfaceKind.WAN:
            self._attr_entity_registry_enabled_default = False

    @property
    @override
    def native_value(self) -> StateType:
        """Return the value of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data, self._ifname)


class DdWrtHardwareSensor(DdWrtEntity, SensorEntity):
    """Temperature, voltage, current, power or fan sensor of the router."""

    def __init__(self, coordinator: DdWrtCoordinator, sensor: HardwareSensor) -> None:
        """Initialize the sensor."""
        device_class, unit = HARDWARE_SENSOR_TYPES[sensor.unit]
        super().__init__(
            coordinator,
            SensorEntityDescription(
                key=sensor.key,
                device_class=device_class,
                entity_category=EntityCategory.DIAGNOSTIC,
                native_unit_of_measurement=unit,
                state_class=SensorStateClass.MEASUREMENT,
            ),
        )
        if device_class is None:
            self._attr_translation_key = "fan_speed"
        elif sensor.label:
            self._attr_translation_key = f"hardware_{device_class}"
            self._attr_translation_placeholders = {"sensor": sensor.label}

    @property
    @override
    def native_value(self) -> float | None:
        """Return the reading of the sensor."""
        return next(
            (
                sensor.value
                for sensor in self.coordinator.data.system.sensors
                if sensor.key == self.entity_description.key
            ),
            None,
        )


class DdWrtClientSensor(DdWrtClientEntity, SensorEntity):
    """Sensor of a client."""

    entity_description: DdWrtClientSensorEntityDescription

    def __init__(
        self,
        coordinator: DdWrtCoordinator,
        description: DdWrtClientSensorEntityDescription,
        mac: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, mac)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.data.info.mac}_{mac}_{description.key}"

    @property
    @override
    def available(self) -> bool:
        """Return whether the client is connected."""
        return super().available and self._mac in self.coordinator.data.clients

    @property
    @override
    def native_value(self) -> StateType:
        """Return the value of the sensor."""
        return self.entity_description.value_fn(self.client)

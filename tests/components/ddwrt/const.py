"""Constants for the DD-WRT tests."""

from datetime import timedelta

from aioddwrt import (
    AccessRule,
    Client,
    HardwareSensor,
    Interface,
    InterfaceKind,
    RouterData,
    RouterInfo,
    SensorUnit,
    SpeedTest,
    SystemStatus,
    Traffic,
    WanStatus,
)

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SSL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)

ROUTER_MAC = "a0:b1:c2:d3:e4:f5"
PHONE_MAC = "aa:bb:cc:00:00:01"
DESKTOP_MAC = "aa:bb:cc:00:00:02"
UNNAMED_MAC = "aa:bb:cc:00:00:03"

USER_INPUT = {
    CONF_HOST: "192.168.1.1",
    CONF_PASSWORD: "secret",
    CONF_SSL: False,
    CONF_USERNAME: "root",
    CONF_VERIFY_SSL: True,
}

ACCESS_RULES = {
    1: AccessRule(enabled=True, name="Bedtime", rule_id=1),
    3: AccessRule(enabled=False, name="Homework", rule_id=3),
}

INFO = RouterInfo(
    firmware_version="DD-WRT v3.0-r58819 std (12/04/24)",
    interfaces=(
        Interface(ifname="br0", kind=InterfaceKind.LAN, name="LAN"),
        Interface(ifname="eth0", kind=InterfaceKind.WAN, name="WAN"),
        Interface(
            ifname="wlan0",
            kind=InterfaceKind.WIRELESS,
            mac="a0:b1:c2:d3:e4:f6",
            name="wlan0",
            ssid="Home",
        ),
    ),
    mac=ROUTER_MAC,
    model="Netgear R7800",
    name="Attic",
    sensor_labels={"cpu_temp0": "CPU"},
)

DATA = RouterData(
    channels={"wlan0": 36},
    clients={
        PHONE_MAC: Client(
            download=2_000_000,
            hostname="phone",
            interface="wlan0",
            ip_address="192.168.1.20",
            mac=PHONE_MAC,
            rx_rate=780.0,
            signal=-52,
            tx_rate=866.7,
            upload=1_000_000,
            wireless=True,
        ),
        DESKTOP_MAC: Client(
            hostname="desktop",
            interface="br0",
            ip_address="192.168.1.10",
            mac=DESKTOP_MAC,
        ),
        UNNAMED_MAC: Client(interface="wlan0", mac=UNNAMED_MAC, wireless=True),
    },
    info=INFO,
    system=SystemStatus(
        connections=142,
        load=(0.1, 0.25, 0.5),
        memory_usage=25.0,
        nvram_usage=31.2,
        sensors=(
            HardwareSensor(
                key="cpu_temp0", label="CPU", unit=SensorUnit.CELSIUS, value=52.1
            ),
            HardwareSensor(
                key="cpu_temp1", label="FAN", unit=SensorUnit.RPM, value=2400
            ),
            HardwareSensor(key="voltage", label=None, unit=SensorUnit.VOLT, value=3.3),
        ),
        uptime=timedelta(days=3, hours=4, minutes=5),
    ),
    traffic={
        "br0": Traffic(received=1_000_000_000, sent=2_000_000_000),
        "eth0": Traffic(received=5_000_000_000, sent=500_000_000),
        "wlan0": Traffic(received=3_000_000_000, sent=4_000_000_000),
    },
    wan=WanStatus(
        gateway="203.0.113.1",
        ip_address="203.0.113.7",
        ipv6_address="2001:db8::7",
        protocol="dhcp",
        speed_test=SpeedTest(download=480.5, latency=9.8, upload=41.2),
        uptime=timedelta(days=2),
    ),
)

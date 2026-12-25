"""Every property is read by its Ayla wire name, through the real Ayla device.

The other read tests mock ``property_values`` with wire names already in it,
which the real library never produces: ayla-iot-unofficial strips a ``set_``
prefix whatever its case, so ``set_temperature`` was stored as
``temperature`` and ``setpoint_c`` read None forever (bdh-app-fireplace#10).
These tests feed raw ``properties.json`` payloads through the real
``ayla_iot_unofficial.device.Device`` instead, and check that a change made
outside this library (the Napoleon app, the remote) to *any* property shows
after the next ``refresh()``.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from ayla_iot_unofficial.device import Device

from pynapoleon import const as C
from pynapoleon.device import Fireplace

DSN = "AC000W000000001"

# Wire name -> (base_type, value). Every value differs from its "unset"
# decode so a property that isn't read shows up as a wrong field.
BASE: dict[str, tuple[str, Any]] = {
    "power_on_off": ("boolean", 1),
    "flame_speed": ("integer", 3),
    "orange_flame": ("integer", 2),
    "yellow_flame": ("integer", 4),
    "heater": ("integer", 1),
    "set_temperature": ("integer", 3),
    "eco_mode": ("boolean", 0),
    "boost_mode": ("boolean", 1),
    "ember_bed_red": ("integer", 255),
    "ember_bed_green": ("integer", 90),
    "ember_bed_blue": ("integer", 0),
    "ember_bed_brightness": ("integer", 3),
    "ember_bed_cycling": ("boolean", 0),
    "top_light_red": ("integer", 10),
    "top_light_green": ("integer", 20),
    "top_light_blue": ("integer", 30),
    "top_light_cycling": ("boolean", 1),
    "current_viewing_favourites": ("string", "partytime"),
    # Read-only outputs the real device also lists; they must not shadow inputs.
    "current_temp_c": ("integer", 21),
    "heater_status": ("boolean", None),
}

# One outside change per wire property, and the state field it must move.
CHANGES: list[tuple[str, Any, str, Any]] = [
    ("power_on_off", 0, "power", False),
    ("flame_speed", 5, "flame_speed", 5),
    ("orange_flame", 1, "orange_flame", 4),
    ("yellow_flame", 5, "yellow_flame", 0),
    ("heater", 2, "heater", 2),
    ("heater", 0, "heater", 0),
    ("set_temperature", 1, "setpoint_c", 18),
    ("set_temperature", 10, "setpoint_c", 27),
    ("set_temperature", 0, "setpoint_c", None),
    ("eco_mode", 1, "eco_mode", True),
    ("boost_mode", 0, "boost_mode", False),
    ("ember_bed_red", 7, "ember_bed_rgb", (7, 90, 0)),
    ("ember_bed_green", 8, "ember_bed_rgb", (255, 8, 0)),
    ("ember_bed_blue", 9, "ember_bed_rgb", (255, 90, 9)),
    ("ember_bed_brightness", 0, "ember_bed_brightness", 0),
    ("ember_bed_cycling", 1, "ember_bed_cycling", True),
    ("top_light_red", 1, "top_light_rgb", (1, 20, 30)),
    ("top_light_green", 2, "top_light_rgb", (10, 2, 30)),
    ("top_light_blue", 3, "top_light_rgb", (10, 20, 3)),
    ("top_light_cycling", 0, "top_light_cycling", False),
    ("current_viewing_favourites", "summerday", "current_favourite", "summerday"),
]


class RawCloudDevice(Device):
    """The real Ayla ``Device``; ``async_update`` reads ``cloud`` like properties.json."""

    def __init__(self) -> None:
        super().__init__(
            ayla_api=None,
            device_dct={
                "dsn": DSN,
                "key": 1,
                "oem_model": "napoleon",
                "model": "AY001",
                "mac": "aabbccddeeff",
                "lan_ip": "192.0.2.9",
                "product_name": "Living Room",
            },
        )
        self.cloud = {name: [t, v] for name, (t, v) in BASE.items()}

    async def async_update(self, property_list=None):
        payload = [
            {"property": {"name": n, "base_type": t, "value": v, "direction": "input"}}
            for n, (t, v) in self.cloud.items()
        ]
        return self._do_update(property_list is None, payload)


@pytest.fixture
def raw_fireplace(stub_client):  # type: ignore[no-untyped-def]
    dev = RawCloudDevice()
    return Fireplace(stub_client(), dev), dev


@pytest.mark.get_params
def test_every_written_property_is_covered():
    """A new writable property needs a row here, or its read is untested."""
    covered = {n for n, *_ in CHANGES}
    writable = set(C.SET_PROPERTY_NAMES.values()) - set(C.SCHEDULE_PROPS) - {"favourite_active"}
    assert writable <= covered, sorted(writable - covered)


@pytest.mark.get_params
async def test_raw_snapshot_decodes_every_field(raw_fireplace):
    fp, _ = raw_fireplace
    state = await fp.refresh()
    assert state.power is True
    assert state.flame_speed == 3
    assert (state.orange_flame, state.yellow_flame) == (3, 1)
    assert state.heater == 1
    assert state.setpoint_c == 20  # wire set_temperature 3 (+17)
    assert (state.eco_mode, state.boost_mode) == (False, True)
    assert state.ember_bed_rgb == (255, 90, 0)
    assert state.ember_bed_brightness == 3
    assert state.ember_bed_cycling is False
    assert state.top_light_rgb == (10, 20, 30)
    assert state.top_light_cycling is True
    assert state.current_favourite == "partytime"
    unread = [f.name for f in dataclasses.fields(state) if getattr(state, f.name) is None and f.name != "online"]
    assert unread == []


@pytest.mark.get_params
@pytest.mark.parametrize(("wire", "value", "field", "expected"), CHANGES)
async def test_outside_change_shows_after_refresh(raw_fireplace, wire, value, field, expected):
    fp, dev = raw_fireplace
    before = await fp.refresh()
    dev.cloud[wire][1] = value  # changed by the Napoleon app / remote
    after = await fp.refresh()
    assert getattr(after, field) == expected
    # Nothing else moved (set_temperature also drives thermostat_on).
    moved = {field, "online"} | ({"thermostat_on"} if wire == "set_temperature" else set())
    assert after.thermostat_on is (after.setpoint_c is not None)
    for f in dataclasses.fields(after):
        if f.name not in moved:
            assert getattr(after, f.name) == getattr(before, f.name), f.name


# -- collisions: Ayla keys by the cleaned name, so read the raw wire names --


@pytest.mark.get_params
@pytest.mark.parametrize(
    "order",
    [("set_temperature", "temperature"), ("temperature", "set_temperature")],
)
async def test_set_temperature_beside_temperature(stub_client, order):
    """Both clean to ``temperature``; the setpoint must come from ``set_temperature``."""
    dev = RawCloudDevice()
    del dev.cloud["set_temperature"]
    raw = {"set_temperature": 2, "temperature": 9}
    for name in order:
        dev.cloud[name] = ["integer", raw[name]]
    state = await Fireplace(stub_client(), dev).refresh()
    assert state.setpoint_c == 19


@pytest.mark.get_params
async def test_lone_get_heater_is_not_read_as_heater(stub_client):
    """``get_heater`` cleans to ``heater`` but isn't the ``heater`` property."""
    dev = RawCloudDevice()
    del dev.cloud["heater"]
    dev.cloud["get_heater"] = ["integer", 2]
    state = await Fireplace(stub_client(), dev).refresh()
    assert state.heater is None
    assert state.flame_speed == 3  # everything else still reads


@pytest.mark.get_params
async def test_capture_wraps_a_device_once(stub_client):
    dev = RawCloudDevice()
    first = Fireplace(stub_client(), dev)
    wrapped = dev._do_update
    second = Fireplace(stub_client(), dev)
    assert dev._do_update is wrapped
    dev.cloud["heater"][1] = 2
    assert (await second.refresh()).heater == 2
    assert (await first.refresh()).heater == 2
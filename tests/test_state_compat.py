"""FireplaceState stays compatible with 0.0.6 callers (positional fields)."""
import dataclasses

from pynapoleon import FireplaceState

# Field order as released in 0.0.6. New fields may only be appended.
FIELDS_0_0_6 = (
    "power", "flame_speed", "orange_flame", "yellow_flame", "heater", "setpoint_c",
    "eco_mode", "boost_mode", "ember_bed_rgb", "ember_bed_brightness", "ember_bed_cycling",
    "top_light_rgb", "top_light_cycling", "current_favourite", "online",
)


def test_0_0_6_fields_keep_their_positions():
    names = tuple(f.name for f in dataclasses.fields(FireplaceState))
    assert names[: len(FIELDS_0_0_6)] == FIELDS_0_0_6
    assert "thermostat_on" in names[len(FIELDS_0_0_6):]


def test_positional_construction_from_0_0_6_lines_up():
    values = (True, 3, 2, 1, 2, 20, True, False, (1, 2, 3), 4, False, (5, 6, 7), True, "partytime", True)
    state = FireplaceState(*values)
    assert {n: getattr(state, n) for n in FIELDS_0_0_6} == dict(zip(FIELDS_0_0_6, values))
    assert state.thermostat_on is None
"""Tests for ``Fireplace._build_state`` (read-side property decoding)."""

from __future__ import annotations

import pytest


@pytest.mark.get_params
async def test_refresh_decodes_full_property_snapshot(
    fireplace_factory, setpoint_property_values
):
    fp, _, ayla_dev = fireplace_factory(property_values=setpoint_property_values)
    state = await fp.refresh()
    assert ayla_dev.async_update.await_count == 1

    assert state.power is True
    assert state.flame_speed == 3
    # orange_flame and yellow_flame use Napoleon's inverted wire scale where
    # wire 5 (and 0, defensively) mean off, and wire 1..4 map to display
    # levels 4..1. pynapoleon presents these on the natural user scale
    # (0 = off, 1..4 = levels from lowest to highest), so the fixture's wire
    # values 2 and 4 surface as user 3 and user 1.
    assert state.orange_flame == 3
    assert state.yellow_flame == 1
    assert state.heater == 1
    assert state.setpoint_c == 22  # 5 + 17
    assert state.thermostat_on is True
    assert state.eco_mode is False
    assert state.boost_mode is True
    assert state.ember_bed_rgb == (255, 128, 0)
    assert state.ember_bed_brightness == 3
    assert state.ember_bed_cycling is True
    assert state.top_light_rgb == (10, 20, 30)
    assert state.top_light_cycling is False
    assert state.current_favourite == "partytime"


@pytest.mark.get_params
async def test_refresh_handles_missing_properties_as_none(fireplace_factory):
    fp, _, _ = fireplace_factory(property_values={})
    state = await fp.refresh()
    assert state.power is None
    assert state.setpoint_c is None
    assert state.thermostat_on is None
    assert state.ember_bed_rgb is None
    assert state.top_light_rgb is None


@pytest.mark.get_params
async def test_refresh_handles_partial_rgb_as_none(fireplace_factory):
    pv = {
        "ember_bed_red": 100,
        # green missing → entire rgb tuple should be None
        "ember_bed_blue": 50,
    }
    fp, _, _ = fireplace_factory(property_values=pv)
    state = await fp.refresh()
    assert state.ember_bed_rgb is None


@pytest.mark.get_params
@pytest.mark.parametrize(
    ("wire", "expected_user"),
    [(0, 0), (1, 4), (2, 3), (3, 2), (4, 1), (5, 0)],
)
async def test_flame_colour_wire_values_decode_to_user_scale(
    fireplace_factory, wire, expected_user
):
    """wire 0 and wire 5 both fold to 'off'; 1..4 invert to user 4..1."""
    pv = {"orange_flame": wire, "yellow_flame": wire}
    fp, _, _ = fireplace_factory(property_values=pv)
    state = await fp.refresh()
    assert state.orange_flame == expected_user
    assert state.yellow_flame == expected_user


@pytest.mark.get_params
def test_info_pulls_metadata_from_ayla_device(fireplace_factory):
    fp, _, _ = fireplace_factory()
    info = fp.info
    assert info.dsn == "AC000W032261383"
    assert info.name == "Living Room"
    assert info.manufacturer == "Napoleon"
    assert info.mac == "aa:bb:cc:dd:ee:ff"
    assert info.lan_ip == "192.168.1.99"
    assert info.sw_version is None  # ayla 1.5 doesn't surface this


@pytest.mark.get_params
def test_is_online_is_none_before_first_refresh(fireplace_factory):
    fp, _, _ = fireplace_factory()
    assert fp.is_online is None


@pytest.mark.get_params
@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, '{"device": {"connection_status": "Online"}}', True),
        (200, '{"device": {"connection_status": "Offline"}}', False),
        (200, '{"device": {"connection_status": "Initializing"}}', None),
        (200, '{"device": {}}', None),
        (200, "not json", None),
        (404, '{"error": "not found"}', None),
        (500, "", None),
    ],
)
async def test_refresh_reads_cloud_connection_status(
    fireplace_factory, fake_response, setpoint_property_values, status, body, expected
):
    fp, client, _ = fireplace_factory(
        property_values=setpoint_property_values,
        response=fake_response(status=status, body=body),
    )
    state = await fp.refresh()
    assert state.online is expected
    assert fp.is_online is expected
    # Property decoding is unaffected by the status read.
    assert state.power is True
    method, url = client.ayla_request.call_args.args
    assert method == "get"
    assert url == "https://ads-field.aylanetworks.com/apiv1/dsns/AC000W032261383.json"


@pytest.mark.get_params
async def test_refresh_status_network_error_is_unknown_not_fatal(fireplace_factory):
    import aiohttp

    fp, client, _ = fireplace_factory(property_values={"power_on_off": 1})
    client.ayla_request.side_effect = aiohttp.ClientError("boom")
    state = await fp.refresh()
    assert state.online is None
    assert state.power is True


@pytest.mark.get_params
async def test_offline_after_online_is_reported(fireplace_factory, fake_response):
    fp, client, _ = fireplace_factory(
        response=fake_response(body='{"device": {"connection_status": "Online"}}')
    )
    await fp.refresh()
    assert fp.is_online is True
    client.ayla_request.return_value = fake_response(
        body='{"device": {"connection_status": "Offline"}}'
    )
    await fp.refresh()
    assert fp.is_online is False


@pytest.mark.get_params
@pytest.mark.parametrize(
    ("wire", "setpoint_c", "on"), [(0, None, False), (1, 18, True), (10, 27, True)]
)
async def test_set_temperature_decodes_off_and_range(
    fireplace_factory, setpoint_property_values, wire, setpoint_c, on
):
    values = dict(setpoint_property_values, set_temperature=wire)
    fp, _, _ = fireplace_factory(property_values=values)
    state = await fp.refresh()
    assert (state.setpoint_c, state.thermostat_on) == (setpoint_c, on)

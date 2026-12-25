# Changelog

## 0.0.7

Breaking for thermostat users; everything else is compatible with 0.0.6.

- **Setpoint encoding fixed.** `set_temperature` is the thermostat: 0 = off,
  1..10 = 18..27 °C (wire = °C - 17). 0.0.6 decoded raw + 18 and allowed
  18..30 °C; those values were one degree high.
- **`decode_setpoint_c()` and `FireplaceState.setpoint_c` now return
  `int | None`**: `None` when the thermostat is off (wire 0). In 0.0.6 a raw 0
  decoded to 18 °C.
- **`set_setpoint_c()` / `encode_setpoint_c()` accept 18..27 °C** (was 18..30);
  values outside raise `NapoleonValueError`.
- New `FireplaceState.thermostat_on` (`bool | None`), appended after `online`
  so positional construction from 0.0.6 is unchanged.
- New `Fireplace.set_thermostat_off()` (writes `set_temperature` = 0).
- New constants `SETPOINT_OFF`, `HEATER_OFF`, `HEATER_FAN_ONLY`, `HEATER_ON`.
- README: heat-mode table (Fan only, On, Eco, Boost, Thermostat, Off).

## 0.0.6

- Read `set_` wire names collision-safe.
## What's Changed

### Automatic Unit Conversion

The integration now automatically converts units between your Home Assistant sensors and the OpenWB2 wallbox. Previously, you had to ensure your source entities used exactly W for power and Wh for energy. Now the integration handles common unit differences:

| Data Type | Accepted Source Units | Conversion |
|-----------|----------------------|------------|
| Power | W, kW, MW | kW ×1000, MW ×1000000 |
| Energy (imported/exported) | Wh, kWh, MWh | kWh ×1000, MWh ×1000000 |
| State of Charge | % | No conversion |

If a sensor's unit doesn't match what the wallbox expects (e.g., a temperature sensor mapped to a power topic), the integration will:
- Skip publishing that data point
- Create a **repair issue** in Settings → Repairs with a direct link to fix the mapping
- Mark the sensor entity as unavailable until the mapping is corrected

### Other Changes
- Entity mappings are immediately published after saving in the options flow (no wait for next state change)
- Options flow now validates units on submit with per-field error messages
- E2e tests are skipped locally by default (run with `pytest -m e2e` in Docker)

**Full changelog**: https://github.com/jakob-ledermann/ha-openwb-forwarder/compare/v0.1.0...v0.2.0

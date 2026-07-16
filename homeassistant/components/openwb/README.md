# OpenWB Integration for Home Assistant

Forwards PV production, battery state, and vehicle charging data from Home Assistant sensor entities to an OpenWB2 wallbox via MQTT.

## Which integration should I use?

| | [openwb2mqtt](https://github.com/a529987659852/openwb2mqtt) | **This integration** |
|---|---|---|
| **Purpose** | Read wallbox state, control chargepoints | Forward external energy data to the wallbox |
| **Data flow** | Wallbox → HA (sensors), HA → Wallbox (commands) | HA → Wallbox (energy data) |
| **What it reads** | Wallbox-internal data (power, SOC, charge state) | HA sensor entities (solar power, battery SOC) |
| **What it writes** | Control commands (charge mode, current limits) | Energy data (PV power, battery SOC, vehicle SOC) |
| **MQTT setup** | Requires Mosquitto bridge to wallbox broker | Direct connection to wallbox's built-in broker |
| **Discovery** | Manual device type + numeric ID | Automatic via MQTT config topics |
| **Use case** | "Show me what my wallbox is doing and let me control it" | "Tell the wallbox about energy sources it can't see natively" |

**Use both** if you want full visibility and control in HA *and* smart charging based on external energy data.

**Use only openwb2mqtt** if your wallbox natively supports all your PV inverters and batteries (via Modbus or HTTP).

**Use only this integration** if you don't need wallbox state in HA, only smart charging based on external data.

## Requirements

- Home Assistant 2024.1 or newer
- OpenWB2 wallbox with firmware 2.1.9 or newer
- MQTT broker access (the wallbox's built-in broker, port 1883)

## Configuration

1. Add the integration via Settings → Devices & Services → Add Integration
2. Enter the wallbox's IP address and optional MQTT credentials
3. The integration discovers PV inverters, batteries, and vehicles via MQTT
4. Map each discovered component's data points to your HA sensor entities

## Development

See [spec/design.md](spec/design.md) for the full design specification with tracked requirements.

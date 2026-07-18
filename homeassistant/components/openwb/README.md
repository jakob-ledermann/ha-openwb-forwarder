# OpenWB Integration for Home Assistant

## High-Level Description

The OpenWB integration enables intelligent electric vehicle charging by forwarding energy data from Home Assistant to an OpenWB2 wallbox. It sends real-time information about your solar (PV) production, home battery state, and vehicle charging status to the wallbox via MQTT, enabling the wallbox to:

- **Prioritize solar charging**: Charge your EV only when excess solar energy is available
- **Coordinate with battery storage**: Avoid charging when your home battery is low
- **Optimize grid import**: Reduce grid dependency by using available renewable energy

This integration is for users who have PV inverters or batteries that the wallbox cannot natively read via Modbus or HTTP. If your wallbox already supports all your energy devices natively, you may not need this integration.

## Which Integration Should I Use?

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

## Prerequisites

- **Home Assistant** 2024.1 or newer
- **OpenWB2 wallbox** with firmware 2.1.9 or newer
- **MQTT broker access**: The wallbox's built-in MQTT broker (default port 1883)
- **Network connectivity**: HA must be able to reach the wallbox's IP address on port 1883

## Installation

### Via HACS (Recommended)

1. Open HACS in Home Assistant
2. Go to **Integrations** → **Search for repositories**
3. Search for "OpenWB" and install the integration
4. Restart Home Assistant

### Manual Installation

1. Download the latest release from [GitHub](https://github.com/home-assistant/core/releases)
2. Copy the `homeassistant/components/openwb/` directory to your Home Assistant's `custom_components/` directory
3. Restart Home Assistant

## Configuration

1. Navigate to **Settings** → **Devices & Services** → **Add Integration**
2. Search for "OpenWB" and select it
3. Enter the wallbox's **IP address** (or hostname) and optional **MQTT credentials**
4. The integration will test the MQTT connection
5. Once connected, the integration automatically discovers PV inverters, batteries, and vehicles via MQTT
6. For each discovered component, map its data points to your HA sensor entities:
   - **PV Inverters**: Power (W) and Energy (Wh)
   - **Batteries**: Power (W), SOC (%), Imported Energy (Wh), Exported Energy (Wh)
   - **Vehicles**: SOC (%)
7. Save the configuration

The integration will then continuously forward HA entity state changes to the wallbox via MQTT.

## Removal

1. Navigate to **Settings** → **Devices & Services** → **OpenWB**
2. Click the three dots menu → **Delete**
3. Confirm the deletion

Removing the integration will:
- Stop all MQTT forwarding to the wallbox
- Remove all sensor entities created by the integration
- Preserve your HA sensor entities (they are not affected)

## Supported Features

### Data Forwarding

The integration forwards the following data to the wallbox:

| Component | Data Point | MQTT Topic | Unit |
|-----------|-----------|------------|------|
| PV Inverter | Power | `openWB/set/pv/{id}/get/power` | W |
| PV Inverter | Energy | `openWB/set/pv/{id}/get/exported` | Wh |
| Battery | Power | `openWB/set/bat/{id}/get/power` | W |
| Battery | SOC | `openWB/set/bat/{id}/get/soc` | % |
| Battery | Imported | `openWB/set/bat/{id}/get/imported` | Wh |
| Battery | Exported | `openWB/set/bat/{id}/get/exported` | Wh |
| Vehicle | SOC | `openWB/set/vehicle/{id}/get/soc` | % |

### Dynamic Discovery

New components (PV inverters, batteries, vehicles) are automatically discovered via MQTT when they are added to the wallbox. The integration will create a repair issue notifying you to configure the new component's data point mappings.

## Troubleshooting

### Integration Not Connecting

- Verify the wallbox's IP address is correct
- Ensure port 1883 is accessible (not blocked by firewall)
- Check if MQTT credentials are required (default: no authentication)

### No Data Being Forwarded

- Verify the sensor entities exist and have valid states
- Check the integration options to ensure data points are mapped correctly
- Review the HA logs for MQTT connection errors

### Components Not Discovered

- Ensure the wallbox firmware supports MQTT discovery (version 2.1.9+)
- Verify the wallbox has PV inverters, batteries, or vehicles configured
- Check the wallbox's MQTT broker is running

## Development

See [spec/design.md](spec/design.md) for the full design specification with tracked requirements.

## Firmware Compatibility

This integration has been tested with OpenWB2 firmware version 2.1.9 and newer. If you experience issues, please check the [OpenWB2 documentation](https://wiki.openwb.de/) for firmware compatibility information.

**Note**: This integration is not affiliated with OpenWB. It is a community-maintained integration for Home Assistant.

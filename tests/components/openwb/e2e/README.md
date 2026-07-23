# OpenWB Integration E2E Tests

End-to-end tests for the OpenWB Home Assistant integration using containers.

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Mosquitto     │◄────│   Home Assistant │◄────│   Test Runner   │
│   (MQTT Broker) │     │   + OpenWB Int.  │     │   (Publisher)   │
└─────────────────┘     └─────────────────┘     └─────────────────┘
```

## Prerequisites

- Docker and Docker Compose installed
- OpenWB integration source code at `homeassistant/components/openwb/`

## Quick Start

### Run E2E Tests (Manual)

```bash
cd tests/components/openwb/e2e
docker compose up --build test-runner
```

### Run with Pytest (Automated)

```bash
cd tests/components/openwb/e2e
docker compose up --build test-runner
```

### View Logs

```bash
docker compose logs -f test-runner
```

### Cleanup

```bash
docker compose down -v
```

## Test Flow

1. **Mosquitto** starts and waits for connections
2. **Home Assistant** starts with the OpenWB integration mounted
3. **Test Runner** waits for HA to be ready
4. Test Runner creates a config entry via HA API
5. Test Runner publishes MQTT messages simulating a wallbox:
   - Device configuration
   - Firmware version
   - Component configs (PV, Battery, Vehicle)
   - State values
6. Test Runner verifies entities appear in HA
7. Test Runner validates state values

## Test Cases

### Manual Test (`run_e2e_tests.py`)

- Verifies HA starts correctly
- Creates OpenWB integration config entry
- Publishes discovery messages
- Verifies all expected entities are created
- Simulates state changes
- Validates entity states match published values

### Pytest Tests (`test_ha_integration.py`)

- `test_create_config_entry`: Verifies config flow creates entry
- `test_pv_discovery_creates_entity`: Verifies MQTT PV discovery creates component
- `test_battery_discovery_creates_entity`: Verifies MQTT battery discovery creates component
- `test_pv_power_forwarded`: Verifies PV power state is forwarded
- `test_battery_soc_forwarded`: Verifies battery SOC state is forwarded
- `test_firmware_incompatible_creates_issue`: Verifies firmware warning
- `test_discover_and_forward`: Full end-to-end flow test

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `HA_URL` | `http://localhost:8123` | Home Assistant URL |
| `MQTT_HOST` | `localhost` | MQTT broker host |
| `MQTT_PORT` | `1883` | MQTT broker port |
| `HA_TOKEN` | (empty) | HA API token (for manual tests) |

## Files

- `docker-compose.yml`: Container definitions
- `mosquitto.conf`: Mosquitto configuration
- `ha-config/configuration.yaml`: HA configuration with MQTT
- `Dockerfile.test`: Test runner container image
- `requirements.txt`: Python dependencies
- `openwb_publisher.py`: MQTT message simulator
- `run_e2e_tests.py`: Manual E2E test runner
- `test_ha_integration.py`: Pytest E2E tests
- `pytest.ini`: Pytest configuration

## Troubleshooting

### HA not starting

Check logs: `docker compose logs homeassistant`

Common issues:
- Port 8123 already in use
- Integration mount path incorrect

### MQTT connection refused

Check logs: `docker compose logs mosquitto`

Ensure Mosquitto is healthy: `docker compose ps`

### Tests failing

Check test runner logs: `docker compose logs test-runner`

Enable debug logging:
```yaml
environment:
  - PYTHONUNBUFFERED=1
```

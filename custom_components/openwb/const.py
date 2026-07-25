"""Constants for the openwb integration."""

import json
from pathlib import Path

DOMAIN = "openwb"

# r[fwd.unit.rules] Expected wallbox units per data type
EXPECTED_UNIT: dict[str, str] = {
    "power": "W",
    "imported": "Wh",
    "exported": "Wh",
    "soc": "%",
}


def get_conversion_factor(source_unit: str | None, data_type: str) -> float | None:
    """Return conversion factor from source_unit to expected wallbox unit.

    Returns None if source_unit is unsupported for data_type.
    Returns 1.0 if source_unit is None (no unit declared).
    """
    if data_type == "power":
        if source_unit in ("W", None):
            return 1.0
        if source_unit == "kW":
            return 1000.0
        if source_unit == "MW":
            return 1_000_000.0
        return None

    if data_type in ("imported", "exported"):
        if source_unit in ("Wh", None):
            return 1.0
        if source_unit == "kWh":
            return 1000.0
        if source_unit == "MWh":
            return 1_000_000.0
        return None

    if data_type == "soc":
        if source_unit in ("%", None):
            return 1.0
        return None

    return None

_FIRMWARE_FILE = Path(__file__).parent / "firmware_versions.json"


def _load_known_firmware() -> set[str]:
    """Load known-compatible firmware versions from external file."""
    try:
        data = json.loads(_FIRMWARE_FILE.read_text())
        return set(data.get("known_compatible", []))
    except FileNotFoundError, json.JSONDecodeError:
        return set()


# r[fw.update] Known-compatible firmware versions.
# This list is maintained independently of the integration code so it can be
# updated without a full integration release.
KNOWN_COMPATIBLE_FIRMWARE: set[str] = _load_known_firmware()

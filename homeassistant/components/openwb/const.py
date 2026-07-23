"""Constants for the openwb integration."""

import json
from pathlib import Path

DOMAIN = "openwb"

_FIRMWARE_FILE = Path(__file__).parent / "firmware_versions.json"


def _load_known_firmware() -> set[str]:
    """Load known-compatible firmware versions from external file."""
    try:
        data = json.loads(_FIRMWARE_FILE.read_text())
        return set(data.get("known_compatible", []))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


# r[fw.update] Known-compatible firmware versions.
# This list is maintained independently of the integration code so it can be
# updated without a full integration release.
KNOWN_COMPATIBLE_FIRMWARE: set[str] = _load_known_firmware()

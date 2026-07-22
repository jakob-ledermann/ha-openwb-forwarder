# Implementation Plan: Firmware List Independently Maintainable (r[fw.update])

## Requirement

r[fw.update] The known-compatible firmware list MUST be maintained independently of the integration code, so it can be updated without a full integration release.

> **Why:** New wallbox firmware releases are frequent. Updating a compatibility list should not require users to update the entire integration. The list can live in a documentation file or a remotely updatable source.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify fw.update]
def test_firmware_list_independently_maintainable() -> None:
    """Property: For the list of known-compatible firmware versions,.

    the list MUST NOT be hardcoded in any Python source file (.py).
    The list MUST be maintainable independently of integration code
    changes.
    """
    # Check that const.py does NOT contain the firmware list
    const_source = (SOURCE_DIR / "const.py").read_text()
    tree = ast.parse(const_source)
    
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "KNOWN_COMPATIBLE_FIRMWARE":
                    # Found hardcoded list in const.py - this fails
                    pytest.fail(
                        "KNOWN_COMPATIBLE_FIRMWARE is hardcoded in const.py. "
                        "It should be in a separate file (e.g., firmware_versions.json) "
                        "or fetched from a remote source."
                    )
    
    # Check that a separate firmware file exists
    firmware_file = SOURCE_DIR / "firmware_versions.json"
    if not firmware_file.exists():
        firmware_file = SOURCE_DIR / "firmware_versions.yaml"
    if not firmware_file.exists():
        firmware_file = SOURCE_DIR / "firmware_versions.txt"
    
    assert firmware_file.exists(), (
        "No firmware versions file found. Expected firmware_versions.json, "
        "firmware_versions.yaml, or firmware_versions.txt in the integration directory."
    )
```

### Step 2: Implement

1. Create `homeassistant/components/openwb/firmware_versions.json`:

```json
{
  "known_compatible": ["2.3.2"],
  "last_updated": "2026-07-22",
  "notes": "List of OpenWB2 firmware versions known to work with this integration."
}
```

2. Update `const.py` to load from file:

```python
import json
from pathlib import Path

_FIRMWARE_FILE = Path(__file__).parent / "firmware_versions.json"

def _load_known_firmware() -> set[str]:
    """Load known-compatible firmware versions from external file."""
    try:
        data = json.loads(_FIRMWARE_FILE.read_text())
        return set(data.get("known_compatible", []))
    except (FileNotFoundError, json.JSONDecodeError):
        # Fallback to empty set if file missing
        return set()

KNOWN_COMPATIBLE_FIRMWARE: set[str] = _load_known_firmware()
```

### Step 3: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_firmware_list_independently_maintainable -v
```

### Step 4: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `homeassistant/components/openwb/firmware_versions.json` - Create new file
2. `homeassistant/components/openwb/const.py` - Load from file instead of hardcoding
3. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement test

## Verification

- [ ] Test passes without skip
- [ ] All existing tests still pass
- [ ] Firmware list is in a separate JSON file
- [ ] Integration loads firmware list from file at startup
- [ ] File can be updated without changing Python code

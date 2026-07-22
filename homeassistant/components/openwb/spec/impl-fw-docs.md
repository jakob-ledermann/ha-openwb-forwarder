# Implementation Plan: Firmware Documentation (r[fw.docs])

## Requirement

r[fw.docs] The integration MUST document known-compatible OpenWB2 firmware versions in its README and manifest.

> **Why:** Users need to verify firmware compatibility before installation. Without clear documentation, users with unsupported firmware may install the integration, encounter failures, and waste time troubleshooting.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify fw.docs]
def test_documented_compatible_firmware() -> None:
    """Property: For the integration's documentation (README or manifest),.

    the documentation MUST contain at least one entry listing a
    known-compatible OpenWB2 firmware version.
    """
    # Check README.md
    readme_path = SOURCE_DIR / "README.md"
    if readme_path.exists():
        readme_content = readme_path.read_text()
        
        # Look for firmware version mention
        import re
        firmware_pattern = r'\d+\.\d+\.\d+'
        if re.search(firmware_pattern, readme_content):
            return  # Found firmware version in README
    
    # Check manifest.json
    manifest_path = SOURCE_DIR / "manifest.json"
    if manifest_path.exists():
        import json
        manifest = json.loads(manifest_path.read_text())
        
        # Check for firmware compatibility in description or docs
        description = manifest.get("description", "")
        if re.search(firmware_pattern, description):
            return  # Found firmware version in manifest
    
    # Check firmware_versions.json
    firmware_path = SOURCE_DIR / "firmware_versions.json"
    if firmware_path.exists():
        import json
        firmware_data = json.loads(firmware_path.read_text())
        if firmware_data.get("known_compatible"):
            return  # Found firmware versions in external file
    
    pytest.fail(
        "No firmware compatibility documentation found. "
        "Expected firmware versions in README.md, manifest.json, "
        "or firmware_versions.json."
    )
```

### Step 2: Implement

Update `README.md` to include firmware compatibility section:

```markdown
## Firmware Compatibility

This integration is tested with the following OpenWB2 firmware versions:

| Firmware Version | Status |
|-----------------|--------|
| 2.3.2 | ✅ Compatible |

For other firmware versions, the integration may work but is not officially tested. If you encounter issues, please check the [OpenWB2 MQTT API documentation](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.2.0%3Aapi) for compatibility.
```

### Step 3: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_documented_compatible_firmware -v
```

### Step 4: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `homeassistant/components/openwb/README.md` - Add firmware compatibility section
2. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement test

## Verification

- [ ] Test passes without skip
- [ ] All existing tests still pass
- [ ] README.md documents compatible firmware versions
- [ ] Documentation is clear and user-friendly
- [ ] Links to external documentation are provided

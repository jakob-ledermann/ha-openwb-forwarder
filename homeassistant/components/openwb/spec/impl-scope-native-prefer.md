# Implementation Plan: Native Preference Documentation (r[scope.native-prefer])

## Requirement

r[scope.native-prefer] Users SHOULD prefer the OpenWB2's built-in component support over this integration when the wallbox natively supports the component.

> **Why:** The wallbox firmware has direct drivers for many common inverters and batteries (e.g., via Modbus TCP or vendor-specific protocols). These native integrations are maintained by the wallbox vendor, support firmware-specific features, and do not depend on HA being online. Using this integration when native support exists adds an unnecessary dependency and a potential point of failure.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify scope.native-prefer]
def test_native_component_preference_documented() -> None:
    """Property: For ANY user-facing documentation produced by this.

    integration (README, docs), the documentation MUST contain a
    statement recommending that users prefer the OpenWB2's built-in
    component support over this integration when native support exists.
    """
    readme_path = SOURCE_DIR / "README.md"
    if not readme_path.exists():
        pytest.fail("README.md not found")
    
    readme_content = readme_path.read_text().lower()
    
    # Look for native preference guidance
    native_keywords = [
        "native support",
        "built-in",
        "modbus",
        "direct connection",
        "wallbox firmware",
        "prefer",
        "recommend",
    ]
    
    found_guidance = any(keyword in readme_content for keyword in native_keywords)
    
    if not found_guidance:
        pytest.fail(
            "README.md does not contain guidance about preferring native support. "
            "Add a section explaining that users should use the wallbox's built-in "
            "component support when available (e.g., via Modbus TCP)."
        )
```

### Step 2: Implement

Update `README.md` to include native preference guidance:

```markdown
## When to Use This Integration

This integration is designed for components that the OpenWB2 wallbox **cannot** communicate with natively. If your PV inverter or battery supports Modbus TCP or other protocols that the wallbox can read directly, you should use the wallbox's built-in component support instead.

**Use this integration when:**
- Your component only publishes data via MQTT to Home Assistant
- The wallbox does not have native drivers for your component
- You need advanced automations or data processing in Home Assistant

**Use native wallbox support when:**
- Your component supports Modbus TCP and the wallbox has a driver for it
- The wallbox firmware natively supports your component type
- You want the simplest, most direct connection

See the [OpenWB2 simpleAPI documentation](https://wiki.openwb.de/doku.php?id=openwb%3Avc%3A2.1.9%3Asimpleapi) for a list of natively supported components.
```

### Step 3: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_native_component_preference_documented -v
```

### Step 4: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `homeassistant/components/openwb/README.md` - Add native preference guidance
2. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement test

## Verification

- [ ] Test passes without skip
- [ ] All existing tests still pass
- [ ] README.md includes guidance about preferring native support
- [ ] Documentation explains when to use this integration vs native support
- [ ] Links to external documentation are provided

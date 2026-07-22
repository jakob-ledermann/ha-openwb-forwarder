# Implementation Plan: Parallel Updates (r[qs.parallel-updates])

## Requirement

r[qs.parallel-updates] The integration MUST specify the number of parallel updates.

> **Why:** Controlling parallel updates prevents overwhelming the MQTT broker or the wallbox with too many simultaneous messages.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - REMOVE the skip marker and implement:

# r[verify qs.parallel-updates]
def test_parallel_updates_specified() -> None:
    """Property: The sensor.py module MUST define a module-level constant.

    PARALLEL_UPDATES with an integer value that controls the maximum
    number of concurrent update coroutines for the sensor platform.
    """
    source = (SOURCE_DIR / "sensor.py").read_text()
    tree = ast.parse(source)
    
    # Find module-level assignment to PARALLEL_UPDATES
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "PARALLEL_UPDATES":
                    # Verify it's an integer
                    assert isinstance(node.value, ast.Constant), (
                        "PARALLEL_UPDATES must be a constant"
                    )
                    assert isinstance(node.value.value, int), (
                        "PARALLEL_UPDATES must be an integer"
                    )
                    # Verify it's 0 (unlimited) or a positive integer
                    assert node.value.value >= 0, (
                        "PARALLEL_UPDATES must be >= 0"
                    )
                    return
    
    pytest.fail("PARALLEL_UPDATES not found in sensor.py")
```

### Step 2: Implement

In `sensor.py`, add the constant:

```python
# At module level, after imports:
PARALLEL_UPDATES = 0  # No limit - MQTT pushes are lightweight
```

### Step 3: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_parallel_updates_specified -v
```

### Step 4: Remove Skip Marker

Remove `@pytest.mark.skip` from the test in `test_unimplemented.py`.

## Files to Modify

1. `homeassistant/components/openwb/sensor.py` - Add `PARALLEL_UPDATES = 0`
2. `tests/components/openwb/test_unimplemented.py` - Remove skip, implement test

## Verification

- [ ] Test passes without skip
- [ ] All existing tests still pass
- [ ] Constant is defined at module level
- [ ] Value is 0 (unlimited) for push-based integrations

# Implementation Plan: Complete Type Annotations (r[qual.typing])

## Requirement

r[qual.typing] The integration MUST have complete type annotations.

> **Why:** Type annotations enable static analysis with mypy, catch bugs at development time, improve IDE autocompletion, and serve as documentation. HA targets platinum quality scale which requires strict typing.

## TDD Approach

**Red → Green → Refactor**

### Step 1: Write Failing Test

```python
# test_unimplemented.py - Add AST-based verification:

# r[verify qual.typing]
def test_complete_type_annotations() -> None:
    """Property: For EVERY function and method in the integration source files,.

    all parameters and return types MUST have type annotations.
    """
    source_files = ["hub.py", "sensor.py", "config_flow.py", "__init__.py"]
    
    for filename in source_files:
        source = (SOURCE_DIR / filename).read_text()
        tree = ast.parse(source)
        
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Check parameters
                for arg in node.args.args:
                    if arg.arg == "self":
                        continue
                    if arg.annotation is None:
                        pytest.fail(
                            f"{filename}:{node.lineno} - "
                            f"Function {node.name} parameter '{arg.arg}' "
                            f"missing type annotation"
                        )
                
                # Check return type
                if node.returns is None:
                    # Allow __init__ to have no return type
                    if node.name != "__init__":
                        pytest.fail(
                            f"{filename}:{node.lineno} - "
                            f"Function {node.name} missing return type annotation"
                        )
```

### Step 2: Run MyPy

```bash
uv run mypy homeassistant/components/openwb/ --ignore-missing-imports
```

### Step 3: Fix Type Issues

Common issues to fix:

1. **hub.py**: Add return types to all methods
2. **sensor.py**: Add type annotations to callback functions
3. **config_flow.py**: Add type annotations to flow methods
4. **__init__.py**: Add type annotations to setup/teardown functions

Example fixes:

```python
# Before:
def _on_disconnect(self, client, userdata, flags, rc, properties=None):

# After:
def _on_disconnect(
    self,
    client: mqtt.Client,
    userdata: None,
    disconnect_flags: mqtt.DisconnectFlags,
    reason_code: mqtt.ReasonCode,
    properties: mqtt.Properties | None,
) -> None:
```

### Step 4: Verify Tests Pass

```bash
uv run pytest tests/components/openwb/test_unimplemented.py::test_complete_type_annotations -v
```

## Files to Modify

1. `homeassistant/components/openwb/hub.py` - Add type annotations
2. `homeassistant/components/openwb/sensor.py` - Add type annotations
3. `homeassistant/components/openwb/config_flow.py` - Add type annotations
4. `homeassistant/components/openwb/__init__.py` - Add type annotations
5. `tests/components/openwb/test_unimplemented.py` - Add AST test

## Verification

- [ ] Test passes
- [ ] All existing tests still pass
- [ ] MyPy reports no errors (or only acceptable warnings)
- [ ] All functions have parameter and return type annotations
- [ ] No `Any` types used unless absolutely necessary

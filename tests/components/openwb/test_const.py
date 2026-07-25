"""Tests for the openwb const module."""

from custom_components.openwb.const import get_conversion_factor
import pytest


# r[verify fwd.unit.rules]
@pytest.mark.parametrize(
    ("source_unit", "data_type", "expected_factor"),
    [
        pytest.param("W", "power", 1.0, id="power-w"),
        pytest.param("kW", "power", 1000.0, id="power-kw"),
        pytest.param("MW", "power", 1_000_000.0, id="power-mw"),
        pytest.param(None, "power", 1.0, id="power-none"),
        pytest.param("°C", "power", None, id="power-unsupported"),
        pytest.param("Wh", "imported", 1.0, id="imported-wh"),
        pytest.param("kWh", "imported", 1000.0, id="imported-kwh"),
        pytest.param("MWh", "imported", 1_000_000.0, id="imported-mwh"),
        pytest.param(None, "imported", 1.0, id="imported-none"),
        pytest.param("kW", "imported", None, id="imported-unsupported"),
        pytest.param("Wh", "exported", 1.0, id="exported-wh"),
        pytest.param("kWh", "exported", 1000.0, id="exported-kwh"),
        pytest.param("MWh", "exported", 1_000_000.0, id="exported-mwh"),
        pytest.param(None, "exported", 1.0, id="exported-none"),
        pytest.param("%", "soc", 1.0, id="soc-percent"),
        pytest.param(None, "soc", 1.0, id="soc-none"),
        pytest.param("kWh", "soc", None, id="soc-unsupported"),
        pytest.param("W", "unknown_type", None, id="unknown-type"),
    ],
)
def test_get_conversion_factor(
    source_unit: str | None,
    data_type: str,
    expected_factor: float | None,
) -> None:
    """Property: For ANY combination of source_unit and data_type, get_conversion_factor.

    MUST return the correct conversion factor, or None if the unit is
    unsupported for that data type.
    """
    assert get_conversion_factor(source_unit, data_type) == expected_factor

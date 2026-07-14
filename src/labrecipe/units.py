"""Package-owned physical unit parsing and dimensional compatibility."""

from __future__ import annotations

import pint

UNIT_REGISTRY = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)


def parse_unit(expression: str) -> pint.Unit:
    """Parse one explicit unit expression using the package registry."""

    return UNIT_REGISTRY.parse_units(expression)


def units_compatible(left: str, right: str) -> bool:
    """Compare physical dimensionality without converting experimental values."""

    return parse_unit(left).dimensionality == parse_unit(right).dimensionality


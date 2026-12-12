"""Reporting units used by the NDCU, and how they map to the 25 districts."""

from __future__ import annotations

# The 26 rows of the weekly bulletin. Ampara district is split in two.
WEEKLY_UNITS = (
    "Colombo", "Gampaha", "Kalutara", "Kandy", "Matale", "Nuwara Eliya", "Galle",
    "Hambantota", "Matara", "Jaffna", "Kilinochchi", "Mannar", "Vavuniya", "Mullaitivu",
    "Batticaloa", "Ampara", "Trincomalee", "Kalmunai", "Kurunegala", "Puttalam",
    "Anuradhapura", "Polonnaruwa", "Badulla", "Monaragala", "Ratnapura", "Kegalle",
)  # fmt: skip

# Daily updates also split out Colombo city (CMC) and part of Kalutara (NIHS).
DAILY_UNITS = (*WEEKLY_UNITS, "CMC", "NIHS")

_PARENT = {"CMC": "Colombo", "NIHS": "Kalutara", "Kalmunai": "Ampara"}
_BY_KEY = {name.lower().replace(" ", ""): name for name in DAILY_UNITS}

DISTRICTS = tuple(name for name in WEEKLY_UNITS if name not in _PARENT)


def canonical(name: str) -> str:
    """Return the standard spelling, for example 'Nuwaraeliya' to 'Nuwara Eliya'."""
    return _BY_KEY[name.lower().replace(" ", "")]


def district_of(unit: str) -> str:
    return _PARENT.get(unit, unit)


def weekly_unit_of(unit: str) -> str:
    """Map a daily unit to its weekly bulletin row. Kalmunai has its own row there."""
    return unit if unit == "Kalmunai" else district_of(unit)

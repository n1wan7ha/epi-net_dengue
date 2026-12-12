"""Turn archived documents into checked numbers.

Readers never correct a number. They report what the document says and whether
it passed its checks. Anything doubtful is left for a person to decide.
"""

from __future__ import annotations

from enum import StrEnum


class ReadError(ValueError):
    """The document does not have the layout we expect."""


class Check(StrEnum):
    OK = "ok"
    MISMATCH = "mismatch"  # rows do not add up to the printed total
    UNCHECKED = "unchecked"  # no readable total to compare with

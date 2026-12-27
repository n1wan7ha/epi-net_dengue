"""The IFRC dengue early-action protocol for Sri Lanka, set beside EPI-NET's forecast.

Source: IFRC (2025) Sri Lanka: Simplified Early Action Protocol - Dengue (sEAP2024LK01,
Operation MDRLK022), approved 3 June 2025. Page numbers are the PDF's.

Its triggers (p. 8) use reported cases from the weekly reports, so they can only fire once
a week's count is out, about 6 days after the week ends. EPI-NET gives, weeks ahead, the
chance that the same line will be passed. The panel shows both and says which is which.

What the protocol leaves open, and how we read it:
- "1.5 times higher than their average caseload": the average is not defined. We use the
  analysis plan's second outbreak rule, the mean of the same weeks (17 days either side)
  in all earlier years from 2007, with a 5-case minimum (computed by `epinet site-data`).
- "weekly caseload exceeding 1,500 cases in the months of May, June, July and December, and
  January": national, per p. 8. A week belongs to the month its last day is in.
- The national forecast is the sum of the 25 district central forecasts. Ranges cannot be
  added that way, so it is a rough guide only, and the panel says so.
- The readiness trigger (Department of Meteorology forecasts over 100 mm average rain in
  the Western Province) needs a rainfall forecast EPI-NET does not collect, so it is shown
  as not checked.
"""

from __future__ import annotations

from datetime import date
from typing import Any

PROTOCOL: dict[str, Any] = {
    "title": "Sri Lanka: Simplified Early Action Protocol \u2013 Dengue",
    "publisher": "IFRC",
    "number": "sEAP2024LK01",
    "operation": "MDRLK022",
    "approved": "2025-06-03",
    "timeframe_years": 2,
    "lead_time": "2\u20134 weeks",
    "budget_chf": 219_999,
    "people_targeted": 16_000,
    "url": "https://go-api.ifrc.org/api/downloadfile/91330/sEAP2024LK01_MDRLK022",
}
TARGET_DISTRICTS = ("Colombo", "Gampaha", "Kalutara", "Kandy", "Jaffna")  # p. 1 and p. 5
NATIONAL_CASES = 1_500  # p. 8
NATIONAL_MONTHS = (12, 1, 5, 6, 7)  # p. 8: May, June, July, December and January
DISTRICT_TIMES = 1.5  # p. 8
DISTRICTS = 25  # a national sum is complete only with all of them
LIKELY = 0.5  # the chance at which the panel calls a forecast week "likely"

TRIGGERS = [
    {
        "id": "readiness",
        "text": "The Department of Meteorology forecasts average rainfall over 100 mm in the"
        " Western Province",
        "page": 8,
        "checked": False,
        "why_not": "Needs the Department of Meteorology's rainfall forecast, which EPI-NET"
        " does not collect.",
    },
    {
        "id": "national",
        "text": "Weekly caseload over 1,500 cases in May, June, July, December or January",
        "page": 8,
        "checked": True,
    },
    {
        "id": "district",
        "text": "Caseload in a target district over 1.5 times its average",
        "page": 8,
        "checked": True,
    },
]


def eligible(week_end: date) -> bool:
    """Is this week in a month where the national trigger applies?"""
    return week_end.month in NATIONAL_MONTHS


def first_likely(weeks: list[dict[str, Any]]) -> str | None:
    """The end of the first forecast week whose chance of passing the line is at least 50%."""
    for week in weeks:
        if week["chance"] is not None and week["chance"] >= LIKELY:
            return str(week["week_end"])
    return None

from datetime import date

from epinet_api import ifrc


def test_the_national_trigger_applies_in_five_months() -> None:
    applies = [m for m in range(1, 13) if ifrc.eligible(date(2026, m, 15))]
    assert applies == [1, 5, 6, 7, 12]


def test_the_first_likely_week() -> None:
    weeks = [
        {"week_end": date(2027, 1, 3), "chance": 0.2},
        {"week_end": date(2027, 1, 10), "chance": None},
        {"week_end": date(2027, 1, 17), "chance": 0.5},
    ]
    assert ifrc.first_likely(weeks) == "2027-01-17"
    assert ifrc.first_likely(weeks[:2]) is None

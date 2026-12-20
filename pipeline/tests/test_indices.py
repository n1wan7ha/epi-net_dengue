from datetime import date

import pytest

from epinet.ingest import indices


def test_nino_uses_the_anomaly_of_region_3_4() -> None:
    text = (
        " YR MON  NINO1+2   ANOM   NINO3    ANOM   NINO4    ANOM NINO3.4    ANOM\n"
        "1982   1   24.28   -0.24   25.84    0.17   28.01   -0.21   26.65    0.08\n"
        "2026  11   27.30    5.68   29.61    4.41   30.04    1.36   30.02    3.20\n"
    )
    assert indices.parse_nino(text) == {date(2026, 11, 1): 3.2}


def test_a_changed_nino_file_is_rejected() -> None:
    with pytest.raises(ValueError):
        indices.parse_nino("YR MON ANOM\n2026 11 3.2\n")


def test_dipole_skips_months_without_a_value() -> None:
    line = "2026 0.1 0.5 " + " ".join(["-9999.000"] * 10)
    text = f" 1870 2026\n{line}\n-9999\nDMI HadISST1.1\n"
    assert indices.parse_dipole(text) == {date(2026, 1, 1): 0.1, date(2026, 2, 1): 0.5}

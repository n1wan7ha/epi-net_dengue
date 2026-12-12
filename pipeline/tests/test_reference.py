from epinet.reference import districts
from epinet.units import DISTRICTS


def test_table_covers_the_same_districts_as_the_bulletins() -> None:
    assert set(districts()) == set(DISTRICTS)
    assert len(districts()) == 25


def test_populations_add_up_to_the_census_totals() -> None:
    assert sum(d.population_2012 for d in districts().values()) == 20_359_439
    assert sum(d.population_2024 for d in districts().values()) == 21_781_800


def test_neighbours_are_known_and_go_both_ways() -> None:
    table = districts()
    for district in table.values():
        assert district.neighbours
        assert district.name not in district.neighbours
        for other in district.neighbours:
            assert district.name in table[other].neighbours


def test_names_use_the_right_script() -> None:
    for d in districts().values():
        assert all("\u0d80" <= c <= "\u0dff" or c == "\u200d" for c in d.name_si), d.name
        assert all("\u0b80" <= c <= "\u0bff" for c in d.name_ta), d.name

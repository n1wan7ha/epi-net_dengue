from epinet.ingest import hospitals

# Two square "districts" side by side; the second has a hole (a lagoon).
SQUARE_A = {"type": "Polygon", "coordinates": [[[80, 7], [81, 7], [81, 8], [80, 8], [80, 7]]]}
SQUARE_B = {
    "type": "MultiPolygon",
    "coordinates": [
        [
            [[81, 7], [82, 7], [82, 8], [81, 8], [81, 7]],
            [[81.4, 7.4], [81.6, 7.4], [81.6, 7.6], [81.4, 7.6], [81.4, 7.4]],
        ]
    ],
}
SHAPES = [("A", SQUARE_A), ("B", SQUARE_B)]


def node(i: int, lat: float, lon: float, **tags: str) -> dict[str, object]:
    return {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": tags}


def test_district_of_respects_holes_and_borders() -> None:
    assert hospitals.district_of(7.5, 80.5, SHAPES) == "A"
    assert hospitals.district_of(7.2, 81.8, SHAPES) == "B"
    assert hospitals.district_of(7.5, 81.5, SHAPES) is None
    assert hospitals.district_of(9.5, 80.5, SHAPES) is None


def test_clean_filters_and_merges_duplicates() -> None:
    elements = [
        node(1, 7.5, 80.5, name="Base Hospital Alpha", **{"name:si": "අල්ෆා රෝහල"}),
        {
            "type": "way",
            "id": 9,
            "center": {"lat": 7.501, "lon": 80.5},
            "tags": {"name": "base hospital  alpha"},
        },
        node(2, 7.2, 81.8, name="Divisional Hospital Beta"),
        node(3, 7.3, 80.3, name="Ayurvedic Hospital"),
        node(8, 7.3, 80.3, name="Aurvedic Center"),
        node(9, 7.3, 80.3, name="National STD / AIDS Control Programme"),
        node(4, 7.3, 80.3, name="Army Hospital"),
        node(5, 7.3, 80.3),
        node(6, 9.9, 80.3, name="Hospital at sea"),
        node(7, 7.6, 80.6, name="Base Hospital Alpha"),
    ]
    kept = hospitals.clean(elements, SHAPES)
    assert kept[0].name_si == "අල්ෆා රෝහල"
    assert [(h.name, h.osm, h.district) for h in kept] == [
        ("Base Hospital Alpha", "node/1", "A"),
        ("Base Hospital Alpha", "node/7", "A"),
        ("Divisional Hospital Beta", "node/2", "B"),
    ]


def test_metres() -> None:
    # One degree of latitude is about 111 km.
    assert 110_000 < hospitals.metres((7.0, 80.0), (8.0, 80.0)) < 112_000

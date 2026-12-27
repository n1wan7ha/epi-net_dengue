"""The demo tools: blurring, the repeated-photo check, the school flag and the person check."""

from __future__ import annotations

import io
import json
import random
import uuid
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import psycopg
import pytest
from conftest import COLOMBO, basic, inside, sign_in, user_id
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from epinet_api import captcha, mock, photos, schools
from epinet_api.config import Settings
from epinet_api.main import create_app

AREA = COLOMBO + "-M3"


def picture(seed: int, size: tuple[int, int] = (1200, 900)) -> Image.Image:
    """A made-up scene of coloured shapes; another seed gives another scene."""
    rng = random.Random(seed)
    image = Image.new("RGB", size, tuple(rng.randrange(256) for _ in range(3)))
    draw = ImageDraw.Draw(image)
    for _ in range(30):
        x, y = rng.randrange(size[0]), rng.randrange(size[1])
        w, h = rng.randrange(50, 500), rng.randrange(50, 400)
        colour = tuple(rng.randrange(256) for _ in range(3))
        draw.rectangle((x, y, x + w, y + h), fill=colour)
    return image


def jpeg(image: Image.Image, quality: int = 90) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


# Photos ------------------------------------------------------------------------------------


def test_the_same_photo_resent_looks_the_same() -> None:
    first = photos.clean(jpeg(picture(1)))
    smaller = photos.clean(jpeg(picture(1).resize((600, 450)), quality=50))
    other = photos.clean(jpeg(picture(2)))
    assert photos.similarity(first.phash, smaller.phash) >= 0.85
    assert photos.similarity(first.phash, other.phash) < 0.85


def test_python_and_database_agree_on_similarity(owner: psycopg.Connection[Any]) -> None:
    rng = random.Random(7)
    for _ in range(50):
        a, b = (rng.randrange(-(1 << 63), 1 << 63) for _ in range(2))
        row = owner.execute("select demo.photo_similarity(%s, %s)", [a, b]).fetchone()
        assert row is not None
        assert row[0] == pytest.approx(photos.similarity(a, b))


def test_a_box_is_blurred_and_the_rest_is_not() -> None:
    image = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(image).text((150, 140), "WP CAB-1234", fill="black")
    out = photos.blur(image, [(140, 130, 120, 30)])
    inside_box = out.crop((140, 130, 260, 160))
    assert len(set(inside_box.get_flattened_data())) < len(
        set(image.crop((140, 130, 260, 160)).get_flattened_data())
    )
    assert out.getpixel((10, 10)) == image.getpixel((10, 10))  # far from the box


def test_clean_blurs_what_it_finds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(photos, "find", lambda image: [(100, 100, 200, 200)])
    cleaned = photos.clean(jpeg(picture(3)))
    assert cleaned.blurred == 1


def test_a_plain_scene_has_no_faces() -> None:
    assert photos.clean(jpeg(picture(4))).blurred == 0


# Repeated photo ----------------------------------------------------------------------------


def free_spot(owner: psycopg.Connection[Any], start_m: float) -> tuple[float, float]:
    """A point in AREA with no report within 60 m."""
    for attempt in range(200):
        lng, lat = inside(owner, AREA, shift_m=start_m + 170 * attempt * (-1) ** attempt)
        row = owner.execute(
            """select st_covers(geom, st_setsrid(st_makepoint(%s, %s), 4326)) and not exists (
                   select 1 from demo.reports r where st_dwithin(st_transform(r.geom, 5234),
                   st_transform(st_setsrid(st_makepoint(%s, %s), 4326), 5234), 60))
               from demo.moh_areas where id = %s""",
            [lng, lat, lng, lat, AREA],
        ).fetchone()
        if row and row[0]:
            return lng, lat
    raise AssertionError("no free spot")


def send(
    client: TestClient,
    lng: float,
    lat: float,
    photo: bytes | None = None,
    headers: dict[str, str] | None = None,
    **extra: str,
) -> Any:
    data = {
        "lat": str(lat),
        "lng": str(lng),
        "category": "tyre",
        "consent_pdpa": "true",
        "client_uuid": str(uuid.uuid4()),
    } | extra
    files = {"photo": ("p.jpg", photo, "image/jpeg")} if photo else None
    return client.post("/api/v1/reports", data=data, files=files, headers=headers or basic())


def test_a_resent_photo_is_marked_as_a_copy(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    lng, lat = free_spot(owner, 900)
    first = send(client, lng, lat, jpeg(picture(10)))
    again = send(client, lng + 0.0001, lat, jpeg(picture(10).resize((800, 600)), quality=60))
    other = send(client, lng, lat + 0.0001, jpeg(picture(11)))
    for r in (first, again, other):
        assert r.status_code == 201, r.text
    assert first.json()["cluster_id"] == again.json()["cluster_id"] == other.json()["cluster_id"]
    rows = dict(
        owner.execute(
            """select r.public_ref, o.public_ref from demo.reports r
               left join demo.reports o on o.id = r.duplicate_of
               where r.public_ref = any(%s)""",
            [[r.json()["public_ref"] for r in (first, again, other)]],
        ).fetchall()
    )
    assert rows[again.json()["public_ref"]] == first.json()["public_ref"]
    assert rows[first.json()["public_ref"]] is None
    assert rows[other.json()["public_ref"]] is None  # another photo of the site is not a copy

    officer = sign_in(client, "moh.colombo.3")
    board = client.get("/api/v1/triage", headers=officer).json()["clusters"]
    mine = next(c for c in board if c["id"] == first.json()["cluster_id"])
    assert (mine["reports"], mine["repeated_photos"], mine["photos"]) == (2, 1, 3)

    shown = client.get(f"/api/v1/clusters/{mine['id']}/photos", headers=officer).json()["photos"]
    assert [p["copy_of"] for p in shown] == [None, first.json()["public_ref"], None]
    assert all(p["src"].startswith("data:image/jpeg;base64,") for p in shown)
    elsewhere = sign_in(client, "moh.colombo.1")
    hidden = client.get(f"/api/v1/clusters/{mine['id']}/photos", headers=elsewhere).json()
    assert hidden["photos"] == []  # another area's officer sees none


# School flag -------------------------------------------------------------------------------


def test_a_site_near_a_school_is_high_priority(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    lng, lat = free_spot(owner, -900)
    owner.execute(
        """insert into demo.schools (osm, name, geom) values ('test/1', 'Test school',
               st_translate(st_transform(st_setsrid(st_makepoint(%s, %s), 4326), 5234), 150, 0))
           on conflict (osm) do update set geom = excluded.geom""",
        [lng, lat],
    )
    near = send(client, lng, lat)
    assert near.status_code == 201, near.text
    cluster = near.json()["cluster_id"]
    row = owner.execute("select near_school from demo.clusters where id = %s", [cluster])
    assert row.fetchone() == ("Test school",)

    officer = sign_in(client, "moh.colombo.3")
    body = {"assigned_phi_id": user_id(owner, "phi.colombo.3a")}
    r = client.post(f"/api/v1/reports/{cluster}/convert-to-task", json=body, headers=officer)
    assert r.status_code == 201, r.text
    assert r.json()["priority"] == "HIGH_NEAR_SCHOOL"
    owner.execute("delete from demo.schools where osm = 'test/1'")


def test_a_site_far_from_schools_is_routine(
    client: TestClient, owner: psycopg.Connection[Any]
) -> None:
    for attempt in range(50):
        lng, lat = free_spot(owner, 300 + 400 * attempt)
        row = owner.execute(
            """select not exists (select 1 from demo.schools s where st_dwithin(s.geom,
                   st_transform(st_setsrid(st_makepoint(%s, %s), 4326), 5234), 400))""",
            [lng, lat],
        ).fetchone()
        if row and row[0]:
            break
    r = send(client, lng, lat)
    cluster = r.json()["cluster_id"]
    officer = sign_in(client, "moh.colombo.3")
    body = {"assigned_phi_id": user_id(owner, "phi.colombo.3b")}
    r = client.post(f"/api/v1/reports/{cluster}/convert-to-task", json=body, headers=officer)
    assert r.status_code == 201, r.text
    assert r.json()["priority"] == "ROUTINE"


def test_the_school_file_is_credited() -> None:
    collection = json.loads(schools.SCHOOLS.read_text(encoding="utf-8"))
    assert collection["attribution"] == schools.ATTRIBUTION
    assert len(collection["features"]) > 1000
    assert schools.SCHOOLS.stat().st_size < 2_000_000


def test_mock_school_priority_follows_the_flag(owner: psycopg.Connection[Any]) -> None:
    rows = owner.execute(
        """select t.priority = 'HIGH_NEAR_SCHOOL', c.near_school is not null, count(*)
           from demo.tasks t join demo.clusters c on c.id = t.cluster_id
           where t.created_by in (select id from demo.users where app_role = 'moh_officer')
             and c.near_school is distinct from 'Test school'
           group by 1, 2"""
    ).fetchall()
    for school_priority, near, _count in rows:
        if school_priority:
            assert near
    assert any(near for _, near, _ in rows), "some mock sites should be near a school"
    assert mock.SCHOOLS == schools.SCHOOLS


# Person check ------------------------------------------------------------------------------


@pytest.fixture
def checked(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The API with the person check on, and Cloudflare replaced by a fake."""
    monkeypatch.setattr(captcha, "verify", lambda secret, token: token == "good-token")
    with_check = replace(
        settings, captcha_site_key=captcha.TEST_SITE_KEY, captcha_secret=captcha.TEST_SECRET
    )
    with TestClient(create_app(with_check)) as c:
        yield c


def test_the_form_learns_the_site_key(client: TestClient, checked: TestClient) -> None:
    assert client.get("/api/v1/demo/captcha", headers=basic()).json()["site_key"] is None
    on = checked.get("/api/v1/demo/captcha", headers=basic()).json()
    assert on["site_key"] == captcha.TEST_SITE_KEY


def test_a_report_without_an_account_needs_the_check(
    checked: TestClient, owner: psycopg.Connection[Any]
) -> None:
    lng, lat = free_spot(owner, 2000)
    assert send(checked, lng, lat).status_code == 403
    assert send(checked, lng, lat, captcha_token="bad-token").status_code == 403
    assert send(checked, lng, lat, captcha_token="good-token").status_code == 201


def test_a_signed_in_citizen_skips_the_check(
    checked: TestClient, owner: psycopg.Connection[Any]
) -> None:
    lng, lat = free_spot(owner, -2000)
    r = send(checked, lng, lat, headers=sign_in(checked, "citizen.2"))
    assert r.status_code == 201, r.text


def test_cloudflare_unreachable_is_not_the_visitors_fault(
    checked: TestClient, owner: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(secret: str, token: str) -> bool:
        raise captcha.CaptchaUnavailable("no network")

    monkeypatch.setattr(captcha, "verify", down)
    lng, lat = free_spot(owner, 2600)
    assert send(checked, lng, lat, captcha_token="good-token").status_code == 503


def test_an_empty_token_is_refused_without_asking_cloudflare() -> None:
    assert captcha.verify(captcha.TEST_SECRET, "") is False
    assert captcha.verify(captcha.TEST_SECRET, "x" * 3000) is False

"""Severe-weather advisories listed by the Disaster Management Centre (DMC).

DMC lists every weather document it publishes on one page: the title, the date
and time (Sri Lanka time) and a PDF link. Most are routine forecasts; we keep
only advisories and warnings (heavy rain, thunderstorms, strong winds, cyclones,
floods) and pass them on unchanged, with a link to DMC's own file. Nothing is
read from the PDFs, so the site never words a warning itself.

The Department of Meteorology's site forbids scripts on its data API
(robots.txt), so we do not use it. NBRO landslide warnings are one article that
is edited in place with no reliable date, so the site links to it instead.
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urljoin

import httpx

SITE = "https://www.dmc.gov.lk"
LISTS = {
    "weather": "/index.php?option=com_dmcreports&view=reports&Itemid=274&report_type_id=2&lang=en",
    "flood": "/index.php?option=com_dmcreports&view=reports&Itemid=274&report_type_id=3&lang=en",
}
NBRO_WARNINGS = (
    "https://www.nbro.gov.lk/index.php?option=com_content&view=article&id=708"
    "&catid=20&Itemid=299&lang=en"
)
SRI_LANKA = timezone(timedelta(hours=5, minutes=30))
KEEP = timedelta(days=3)

# The first matching rule names the kind; titles that match none are routine.
_ROUTINE = re.compile(
    r"weather (forecast|report)|fishermen|multi-?day boats|sea areas|water level|withdrawal",
    re.IGNORECASE,
)
_KINDS = (
    ("cyclone", re.compile(r"cyclon|low[- ]pressure|depression", re.IGNORECASE)),
    ("flood", re.compile(r"flood", re.IGNORECASE)),
    ("heavy_rain", re.compile(r"heavy rain", re.IGNORECASE)),
    ("thunderstorm", re.compile(r"thunder|lightning", re.IGNORECASE)),
    ("wind", re.compile(r"strong wind", re.IGNORECASE)),
    ("special", re.compile(r"special weather bulletin", re.IGNORECASE)),
)
_TAMIL = re.compile(r"\(\s*tamil(\s+language)?\s*\)", re.IGNORECASE)
_ROW = re.compile(r"<tr.*?</tr>", re.DOTALL)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL)
_HREF = re.compile(r'href="([^"]+\.pdf)"', re.IGNORECASE)


class DmcError(RuntimeError):
    """The DMC page did not look as expected."""


@dataclass(frozen=True)
class Advisory:
    kind: str
    title: str
    tamil: bool
    issued: str
    url: str


def _text(cell: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


def _file_words(url: str) -> str:
    """The words of a PDF's file name. DMC sometimes gives an advisory a routine title
    ("Weather Forecast") while the file keeps its real name
    ("Advisory_for_Thunderstorms_1230hrs_on_26__1798270182.pdf")."""
    name = unquote(url.rsplit("/", 1)[-1]).removesuffix(".pdf")
    return " ".join(re.sub(r"__\d+$", "", name).replace("_", " ").split())


def kind(title: str) -> str | None:
    """The kind of advisory a title names, or None for routine documents."""
    plain = _TAMIL.sub("", title)
    if _ROUTINE.search(plain):
        return None
    for name, pattern in _KINDS:
        if pattern.search(plain):
            return name
    return "special" if re.search(r"\b(advisory|warning)\b", plain, re.IGNORECASE) else None


def parse(page: str) -> list[Advisory]:
    """Read the advisories from one DMC report list."""
    found = []
    rows = 0
    for row in _ROW.findall(page):
        cells = _CELL.findall(row)
        link = _HREF.search(row)
        if len(cells) < 3 or link is None:
            continue
        title, day, hour = (_text(c) for c in cells[:3])
        try:
            issued = datetime.strptime(f"{day} {hour}", "%Y-%m-%d %H:%M").replace(tzinfo=SRI_LANKA)
        except ValueError:
            continue
        rows += 1
        url = urljoin(SITE, html.unescape(link.group(1)))
        name = kind(title)
        if name is None:
            name = kind(_file_words(url))
            if name is None:
                continue
            title = _file_words(url)
        found.append(
            Advisory(
                kind=name,
                title=title,
                tamil=bool(_TAMIL.search(title)),
                issued=issued.isoformat(),
                url=url,
            )
        )
    if rows == 0:
        raise DmcError("no dated rows found; the page layout may have changed")
    return found


def recent(items: list[Advisory], now: datetime) -> list[Advisory]:
    """The advisories issued in the last three days, newest first, without repeats."""
    seen = set()
    kept = []
    for item in sorted(items, key=lambda a: a.issued, reverse=True):
        if item.url in seen or now - datetime.fromisoformat(item.issued) > KEEP:
            continue
        seen.add(item.url)
        kept.append(item)
    return kept


def fetch(client: httpx.Client, now: datetime) -> list[Advisory]:
    """Read every DMC list and keep the recent advisories."""
    items: list[Advisory] = []
    for path in LISTS.values():
        response = client.get(urljoin(SITE, path))
        response.raise_for_status()
        items.extend(parse(response.text))
    return recent(items, now)


def content(items: list[Advisory], checked: datetime) -> dict[str, object]:
    return {
        "schema": 1,
        "checked": checked.astimezone(SRI_LANKA).isoformat(timespec="minutes"),
        "source": SITE,
        "landslides": NBRO_WARNINGS,
        "items": [asdict(item) for item in items],
    }


def needs_writing(
    old: dict[str, object] | None, new: dict[str, object], refresh: timedelta
) -> bool:
    """Write when the advisories change, or to renew the check time every few hours.

    Writing on every run would add a commit every half hour.
    """
    if old is None or old.get("items") != new["items"] or old.get("schema") != new["schema"]:
        return True
    checked = old.get("checked")
    if not isinstance(checked, str):
        return True
    return datetime.fromisoformat(str(new["checked"])) - datetime.fromisoformat(checked) >= refresh

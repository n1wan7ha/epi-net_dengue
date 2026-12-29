"""Write the app's strings.xml files, so the app and the website say the same things.

Shared text comes from web/src/dictionaries; text only the app needs is in app_text.json and app_lists.json.
Run after changing any of them: python android/dengue/tools/from_site.py
"""

import json
import re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RES = HERE.parent / "src/main/res"

# Name in the app: path in the dictionary, and the placeholders in the order the app fills them.
ONE = {
    "app_name": ("site.name",),
    "say_none": ("now.sayNone", "place", "when"),
    "in_this_week": ("now.inThisWeek",),
    "this_week": ("now.thisWeek",),
    "likely": ("now.likely", "n", "low", "high"),
    "ended": ("now.ended",),
    "tap_start": ("now.tapStart",),
    "tap_some": ("now.tapSome", "n", "item"),
    "tap_all": ("now.tapAll",),
    "again": ("now.again",),
    "ahead": ("now.ahead", "place"),
    "too_low": ("now.tooLow",),
    "choose": ("hospitals.choose",),
    "share_tip": ("now.shareTip",),
    "share_numbers": ("now.shareNumbers", "days", "n", "low", "high", "date"),
    "more_data": ("now.moreData",),
    "not_safe": ("now.notSafe",),
    "todo_high": ("now.todoHigh", "place"),
    "todo_low": ("now.todoLow",),
    "why_low": ("now.whyLow",),
    "why_high": ("now.whyHigh",),
    "places": ("places.title",),
    "places_empty": ("places.empty",),
    "add_place": ("places.add",),
    "remove": ("places.remove",),
    "remove_one": ("places.removeOne", "place"),
    "clean_title": ("clean.title",),
    "clean_intro": ("clean.intro",),
    "fever_note": ("fever.notDiagnosis",),
    "fever_review": ("fever.review",),
    "hospitals_saved": ("hospitals.asOf",),
    "call": ("fever.call",),
    "call_help": ("fever.callHelp",),
    "danger_title": ("safety.warningTitle",),
    "danger_note": ("safety.warningNote",),
    "care_title": ("safety.careTitle",),
    "sources": ("safety.sources",),
    "weather": ("weather.strip",),
    "what_to_do": ("weather.what",),
    "review": ("footer.review",),
    "no_forecast": ("home.noData",),
    "loading": ("home.loading",),
}
LISTS = {
    "months": "months",
    "levels": "now.levels",
    "say": "now.say",
    "items": "now.items",
    "danger": "safety.warning",
    "care": "safety.care",
}


def find(tree, path):
    for key in path.split("."):
        tree = tree[key]
    return tree


def number(text, names):
    if names:
        text = text.replace("%", "%%")  # Android reads a single % as the start of a placeholder
    for i, name in enumerate(names, 1):
        text = text.replace("{" + name + "}", f"%{i}$s")
    return text


def xml(text):
    text = text.replace("&", "&amp;").replace("<", "&lt;")
    return text.replace("'", "\\'").replace('"', '\\"')


def main():
    own = json.loads((HERE / "app_text.json").read_text(encoding="utf-8"))
    own_lists = json.loads((HERE / "app_lists.json").read_text(encoding="utf-8"))
    hospitals = json.loads((ROOT / "web/public/data/hospitals.json").read_text(encoding="utf-8"))
    for i, (language, folder) in enumerate(
        (("en", "values"), ("si", "values-si"), ("ta", "values-ta"))
    ):
        d = json.loads(
            (ROOT / f"web/src/dictionaries/{language}.json").read_text(encoding="utf-8")
        )
        d["footer"].setdefault("review", "")
        # The app carries the same hospital list as the site, so the date is known here.
        saved = date.fromisoformat(hospitals["osm_base"][:10])
        name = d["months"][saved.month - 1]
        day = f"{saved.year} {name} {saved.day}" if language == "si" else f"{saved.day} {name} {saved.year}"
        d["hospitals"]["asOf"] = d["hospitals"]["asOf"].replace("{date}", day)
        out = ["<!-- Made by tools/from_site.py. Change the text there, not here. -->", "<resources>"]
        for name, (path, *names) in ONE.items():
            out.append(f'    <string name="{name}">{xml(number(find(d, path), names))}</string>')
        for name, texts in own.items():
            text = re.sub(r"\{(n?)(\d)\}", lambda m: f"%{m[2]}${'d' if m[1] else 's'}", texts[i])
            out.append(f'    <string name="{name}">{xml(text)}</string>')
        lists = {name: find(d, path) for name, path in LISTS.items()}
        lists["todo"] = [title for title, _ in d["now"]["todo"]]
        lists["todo_help"] = [text for _, text in d["now"]["todo"]]
        lists["kinds"] = [d["places"]["kinds"][k] for k in ("work", "school", "trip", "family")]
        lists |= {name: [t[i] for t in texts] for name, texts in own_lists.items()}
        kinds = ("cyclone", "flood", "heavy_rain", "thunderstorm", "wind", "special")
        lists["warnings"] = [d["alerts"]["kinds"][k] for k in kinds]
        for name, items in lists.items():
            out.append(f'    <string-array name="{name}">')
            out += [f"        <item>{xml(number(t, ('place', 'when')))}</item>" for t in items]
            out.append("    </string-array>")
        out.append("</resources>")
        (RES / folder / "strings.xml").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

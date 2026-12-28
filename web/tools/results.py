"""Write src/data/results.json, the test scores shown on the "How it works" page.

    epinet report --period development --step 6 > report.txt     (in pipeline/)
    python tools/results.py report.txt

The numbers are copied from the report, never typed by hand. Development weeks only
(2020-2025): 2026 is the sealed hold-out and is not here.
"""

import json
import re
import sys
from pathlib import Path

SHOWN = [
    "forest-5-third", "seasonal-naive", "persistence", "sarima", "negative-binomial",
    "timesfm-2.5", "chronos-2", "lightgbm-15-0.05", "ensemble",
]

text = Path(sys.argv[1]).read_text(encoding="utf8")
first = text.splitlines()[0]
assert first.startswith("development") and "step 6" in first, "this is not the step 6 development report"
found = {}
for line in text.split("Outbreaks")[0].splitlines():
    m = re.match(r"(\S+)\s+([\d.]+)\s+([\d.]+)\s+[\d.]+\s+\d+%\s+[\d.]+\s+(\d+)%\s+[\d.]+\s+(\d+)%", line)
    if m:
        found[m[1]] = {"wis": float(m[2]), "mae": float(m[3]), "cover80": int(m[4]), "cover95": int(m[5])}
rows = [{"model": name, **found[name]} for name in SHOWN]
out = Path(__file__).parent.parent / "src/data/results.json"
out.write_text(json.dumps({"period": "2020-2025", "step": 6, "models": rows}, indent=2) + "\n", encoding="utf8", newline="\n")
print(f"{len(rows)} models written")

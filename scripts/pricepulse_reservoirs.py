"""All-India reservoir storage for PricePulseIndia's CPI forecast, read from reservoirs.earth/india.

Prints nothing of the figures (these logs are public and the figures are CWC's, which CWC does not let others
republish): it writes one small JSON file for the private R2 bucket and says only whether the read worked.

python scripts/pricepulse_reservoirs.py OUT.json [RAW.html.gz]
                                                          read the page, write OUT.json (and the page as served)
python scripts/pricepulse_reservoirs.py --probe           show the page's shape with every digit masked
"""

from __future__ import annotations

import gzip
import html
import json
import re
import sys
import urllib.request
from datetime import UTC, datetime

URL = "https://reservoirs.earth/india"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
NUM = r"(\d+(?:\.\d+)?)"


def fetch_page() -> bytes:
    req = urllib.request.Request(URL, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed host
        return r.read()


def page_text(body: bytes) -> str:
    raw = body.decode("utf-8", "replace")
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def parse(text: str) -> dict:
    """The national block: "reservoir levels 53.6 % full Against a year ago -19.6 points from 73.2 % ..."

    The year-ago change is on the same reservoirs both years, so the like-for-like ratio is
    (from + change) / from, kept as pct_full_last_year_same and change_points_year.
    """
    out: dict = {}
    if m := re.search(rf"reservoir levels\s*{NUM}\s*%\s*full", text, re.I):
        out["pct_full"] = float(m.group(1))
    if m := re.search(rf"Against a year ago\s*([-−+]?)\s*{NUM}\s*points\s*from\s*{NUM}\s*%", text, re.I):
        sign = -1.0 if m.group(1) in ("-", "−") else 1.0
        out["change_points_year"] = sign * float(m.group(2))
        out["pct_full_last_year"] = float(m.group(3))
    if m := re.search(rf"stored\s*{NUM}\s*BCM\s*of\s*{NUM}\s*BCM", text, re.I):
        out["storage_bcm"], out["capacity_bcm"] = float(m.group(1)), float(m.group(2))
    if m := re.search(r"Updated\s+([A-Z][a-z]{2,8}\.? \d{1,2}, \d{4})", text):
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                out["as_of"] = datetime.strptime(m.group(1).replace(".", ""), fmt).date().isoformat()
                break
            except ValueError:
                continue
    return out


def main(argv: list[str]) -> int:
    body = fetch_page()
    text = page_text(body)
    if argv and argv[0] == "--probe":
        for key in ("% full", "BCM", "Updated", "year ago", "normal"):
            for m in list(re.finditer(re.escape(key), text, re.I))[:3]:
                print(key, "|", re.sub(r"\d", "#", text[max(0, m.start() - 120) : m.end() + 120]))
        print("parsed keys:", sorted(parse(text)))
        return 0
    got = parse(text)
    need = {"pct_full", "pct_full_last_year", "change_points_year", "as_of"}
    if not need <= got.keys():
        print(f"::error::reservoirs.earth page changed: missing {sorted(need - got.keys())}")
        return 1
    got |= {"source": "reservoirs.earth/india (CWC weekly bulletin)", "read_at": datetime.now(UTC).isoformat(timespec="seconds")}
    with open(argv[0], "w", encoding="utf-8") as fh:
        json.dump(got, fh)
    if len(argv) > 1:  # the whole page as served (every region and reservoir), for the private bucket only
        with open(argv[1], "wb") as fh:
            fh.write(gzip.compress(body, mtime=0))
    print("read ok, as of", got["as_of"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

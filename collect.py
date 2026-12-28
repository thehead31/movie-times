"""Collects session times for Grandma's three cinemas and writes data.json."""
import json, re, urllib.request
from datetime import datetime, timedelta
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

NZ = ZoneInfo("Pacific/Auckland")
UA = {"User-Agent": "family-cinema-times (personal, non-commercial)"}
VEEZI = "https://ticketing.oz.veezi.com"
HOYTS_API = "https://apim-aea.hoyts.co.nz/cinemaapi-nz-live/api/"

CINEMAS = [
    {"id": "bridgeway", "name": "Bridgeway", "phone": "09 481 0040",
     "url": VEEZI + "/sessions/cf4esppshx7mcjpd1c5j74xc70"},
    {"id": "lido", "name": "Lido", "phone": "09 630 1500",
     "url": VEEZI + "/sessions/?siteToken=44jhqw8sp4yq2nqg34rjkytmdg"},
    {"id": "berkeley", "name": "Berkeley Mission Bay (HOYTS)", "phone": "",
     "url": "https://www.hoyts.co.nz/cinemas/berkeley-mission-bay"},
]

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8")

class Films(HTMLParser):
    """Reads title, rating, description and poster from a Veezi page."""
    def __init__(self):
        super().__init__()
        self.films, self.cur, self.field = {}, None, None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "img" and "poster" in cls:
            src = a.get("src") or ""
            self.poster = VEEZI + src if src.startswith("/") else src
        elif tag == "h3" and "title" in cls:
            self.field, self.buf = "title", ""
        elif tag == "span" and "censor" in cls:
            self.field, self.buf = "rating", ""
        elif tag == "p" and "film-desc" in cls:
            self.field, self.buf = "desc", ""
    def handle_data(self, data):
        if self.field:
            self.buf += data
    def handle_endtag(self, tag):
        if not self.field or tag != {"title": "h3", "rating": "span", "desc": "p"}[self.field]:
            return
        text = " ".join(self.buf.split())
        if self.field == "title":
            self.cur = self.films.setdefault(text, {"poster": getattr(self, "poster", "")})
        elif self.cur is not None and text:
            self.cur[self.field] = text
        self.field = None

def veezi(cinema):
    page = get(cinema["url"])
    parser = Films()
    parser.feed(page)
    events = []
        for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        data = json.loads(block)
        if isinstance(data, list):
            events = data
    out = []
    for e in events:
        film = parser.films.get(e["name"].strip(), {})
        out.append({"title": e["name"].strip(), "start": e["startDate"][:16], "book": e["url"],
                    "rating": film.get("rating", ""), "desc": film.get("desc", ""),
                    "poster": film.get("poster", "")})
    return out

def hoyts(cinema):
    sessions = json.loads(get(HOYTS_API + "sessions/1013"))
    movies = {}
    for m in json.loads(get(HOYTS_API + "movies")):
        for code in str(m.get("vistaId", "")).split(","):
            movies[code] = m
    out = []
    for s in sessions:
        m = movies.get(s["movieId"], {})
        out.append({"title": m.get("name") or "Movie name unavailable",
                    "start": s["date"][:16],
                    "book": "https://www.hoyts.co.nz" + s["link"] if s.get("link") else cinema["url"],
                    "rating": (m.get("rating") or {}).get("id", ""),
                    "desc": m.get("summary") or "", "poster": ""})
    return out

def main():
    now = datetime.now(NZ)
    first = now.strftime("%Y-%m-%d")
    last = (now + timedelta(days=6)).strftime("%Y-%m-%d")
    result = {"updated": now.isoformat(timespec="minutes"), "cinemas": []}
    for c in CINEMAS:
        entry = dict(c, ok=True, sessions=[])
        try:
            found = (hoyts if c["id"] == "berkeley" else veezi)(c)
            if not found:
                raise ValueError("no sessions found")
            entry["sessions"] = [s for s in found if first <= s["start"][:10] <= last]
        except Exception as error:
            entry["ok"] = False
            print(f"{c['name']}: FAILED - {error}")
        else:
            print(f"{c['name']}: {len(entry['sessions'])} sessions")
        result["cinemas"].append(entry)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(result, f)

if __name__ == "__main__":
    main()

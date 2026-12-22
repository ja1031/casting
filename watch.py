"""Checks each theater page in sources.json, writes RSS feeds plus index.html to site/.
A page's text is compared with the last good copy in state.json; new text becomes a feed item."""
import difflib, hashlib, html, json, os, re, sys, time
from datetime import datetime, timedelta, timezone, date
from email.utils import format_datetime
from math import radians, sin, cos, asin, sqrt
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

BASE = os.environ.get("FEED_BASE_URL", "").rstrip("/")
NOW = datetime.now(timezone.utc)
TODAY = NOW.astimezone(ZoneInfo("America/Los_Angeles")).date()
UA = {"User-Agent": "Mozilla/5.0 (compatible; TheaterCastingFeed/1.0; personal audition RSS)"}
ACT = re.compile(r"audition|casting|\bcast\b|\bactors?\b|\bperformers?\b|\bEPA\b|self.?tape|breakdown", re.I)
CALL = re.compile(r"audition|callback|open call|self.?tape|deadline|submi|\bdue\b", re.I)
GONE = re.compile(r"page not found|page you (are|were) looking for|too many requests|just a moment|client challenge", re.I)
MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?"
                  r"(?:\s*(?:&|-|–|and)\s*(\d{1,2})\b(?!\d))?(?:,?\s+(20\d\d))?", re.I)
MONTH = re.compile(r"\b(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?,?\s+(20\d\d)\b", re.I)
BLOCK = ["p","li","h1","h2","h3","h4","h5","h6","div","td","tr","section","article","br"]

def miles(a, o, a0=34.0537, o0=-118.2427):
    a, o, a0, o0 = map(radians, (a, o, a0, o0))
    return 3959 * 2 * asin(sqrt(sin((a-a0)/2)**2 + cos(a)*cos(a0)*sin((o-o0)/2)**2))

def extract(page):
    s = BeautifulSoup(page, "html.parser")
    for t in s(["script","style","nav","noscript","form","svg","iframe","template"]): t.decompose()
    for t in s.find_all(["header","footer"]):
        if not t.find_parent(["article","main"]): t.decompose()
    root = s.find("main") or s.body or s
    if len(root.get_text(strip=True)) < 60: root = s.body or s
    for t in root.find_all(BLOCK): t.insert_before("\n"); t.append("\n")
    out = []
    for l in root.get_text("").split("\n"):
        l = re.sub(r"[\s\u200b\xa0]+", " ", l).strip()
        l = re.sub(r"\d{4}-\d\d-\d\dT[\d:+.Z-]+", "", l).strip()
        if len(l) > 2 and l not in out[-3:]: out.append(l)
    return out

def fetch(url):
    err = ""
    for wait in (0, 25, 60):
        time.sleep(wait)
        try:
            r = requests.get(url, headers=UA, timeout=30)
        except requests.RequestException as e:
            err = type(e).__name__; continue
        if r.status_code == 200:
            lines = extract(r.content.decode(r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else "utf-8", "replace"))
            txt = " ".join(lines)
            if len(txt) < 40: return None, "page came back empty"
            if len(txt) < 600 and GONE.search(txt): return None, "page missing or blocked"
            return lines, ""
        err = f"HTTP {r.status_code}"
        if r.status_code not in (429, 500, 502, 503): break
    return None, err

def dates(line):
    for m in DATE.finditer(line):
        mo = MON.index(m[1][:3].lower()) + 1
        for d in (m[2], m[3]):
            if not d: continue
            try:
                if m[4]: yield date(int(m[4]), mo, int(d))
                else: yield min((date(TODAY.year+k, mo, int(d)) for k in (-1,0,1)), key=lambda x: abs((x-TODAY).days))
            except ValueError: pass
    for m in MONTH.finditer(line):  # "mid-March 2027" counts until the month is over
        yield date(int(m[2]), MON.index(m[1][:3].lower()) + 1, 28)

def upcoming(lines):
    """Lines giving a date from today on, on or just under an audition/deadline heading."""
    hits, ctx, title = [], 0, ""
    for n, l in enumerate(lines):
        if re.search(r"now casting for|auditions? for", l, re.I): title = l if len(l) > 45 else f"{l} {lines[n+1] if n+1 < len(lines) else ''}"
        if CALL.search(l): ctx = 3
        elif re.search(r"perform|rehears|opening|closing|tech", l, re.I): ctx = 0
        if ctx and any(d >= TODAY for d in dates(l)) and not re.match(r"(first )?(performance|rehearsal|preview|opening|closing)", l, re.I):
            hits.append(f"{title}: {l}" if title and len(l) < 60 and title != l else l)
        ctx = max(0, ctx-1)
    return hits

def item(s, kind, title, lines):
    body = "".join(f"<li>{html.escape(l[:300])}</li>" for l in lines[:12])
    pay = ("Pays: " if s["pay"] == "confirmed" else "Pay unconfirmed: ") + s["pay_basis"]
    desc = f"<p><b>{html.escape(s['city'])}</b> · {html.escape(pay)}</p><ul>{body}</ul>"
    gid = hashlib.sha1((s["url"] + kind + title + "|".join(lines)).encode()).hexdigest()
    return dict(id=gid, region=s["region"], theater=s["name"], kind=kind, title=title, link=s["url"], desc=desc, date=NOW.isoformat())

def rss(title, items, path):
    x = html.escape
    out = ['<?xml version="1.0" encoding="UTF-8"?>','<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
        f"<title>{x(title)}</title><link>{x(BASE or 'https://example.com')}/</link>",
        "<description>New audition and casting text found on theater websites</description><language>en-us</language>",
        f"<lastBuildDate>{format_datetime(NOW)}</lastBuildDate>"]
    if BASE: out.append(f'<atom:link href="{x(BASE)}/{path}" rel="self" type="application/rss+xml"/>')
    for i in items:
        out.append(f"<item><title>{x(i['title'])}</title><link>{x(i['link'])}</link><guid isPermaLink=\"false\">{i['id']}</guid>"
            f"<pubDate>{format_datetime(datetime.fromisoformat(i['date']))}</pubDate><category>{x(i['region'])}</category>"
            f"<category>{x(i['kind'])}</category><description>{x(i['desc'])}</description></item>")
    out.append("</channel></rss>")
    open("site/"+path, "w", encoding="utf-8").write("\n".join(out))

def main():
    src = json.load(open("sources.json", encoding="utf-8"))
    st = json.load(open("state.json", encoding="utf-8")) if os.path.exists("state.json") else {"pages": {}, "items": []}
    new = []
    for s in src:
        p = st["pages"].setdefault(s["url"], {"lines": None, "fails": 0})
        lines, err = fetch(s["url"]); time.sleep(4)
        if lines and p["lines"] and len(" ".join(lines)) < 0.2*len(" ".join(p["lines"])) and p["fails"] < 2:
            lines, err = None, "page suddenly much shorter; rechecking next run"
        if lines is None:
            p["fails"] += 1; p["error"] = err
            if p["fails"] == 3: new.append(item(s, "problem", f"{s['name']}: page can't be read, check it by hand", [err]))
            print(f"FAIL  {s['name']}: {err}"); continue
        keep = lines if s["mode"] == "all" else [l for i,l in enumerate(lines) if any(ACT.search(k) for k in lines[max(0,i-1):i+2])]
        up = upcoming(keep)
        if p["lines"] is None:
            if up: new.append(item(s, "open", f"{s['name']}: audition dates posted", up))
            note = "first check"
        else:
            old = set(p["lines"])
            added = [l for l in keep if l not in old and len(l) > 3 and not (len(l) > 40 and difflib.get_close_matches(l, old, 1, 0.97) and not DATE.search(l))]
            if added: new.append(item(s, "open" if upcoming(added) else "update", f"{s['name']}: casting page updated", added))
            note = f"{len(added)} new lines"
        p.update(lines=keep if s["mode"] == "casting" else lines, fails=0, error="", checked=NOW.isoformat(), upcoming=up)
        print(f"ok    {s['name']}: {note}, {len(up)} upcoming dates")
    seen = {i["id"] for i in st["items"]}
    st["items"] = [i for i in new if i["id"] not in seen] + st["items"]
    cut = (NOW - timedelta(days=120)).isoformat()
    st["items"] = [i for i in st["items"] if i["date"] > cut][:300]
    json.dump(st, open("state.json","w",encoding="utf-8"), indent=1, ensure_ascii=False)
    os.makedirs("site", exist_ok=True)
    rss("Theater Casting: All Regions", st["items"], "all.xml")
    for r in sorted({s["region"] for s in src}):
        rss(f"Theater Casting: {r.replace('-',' ').title()}", [i for i in st["items"] if i["region"] == r], f"{r}.xml")
    page(src, st)
    ok = sum(st["pages"][s["url"]]["fails"] == 0 for s in src)
    print(f"{ok}/{len(src)} pages read, {len(new)} new items")
    if ok < len(src)/2: sys.exit("More than half the pages failed")

def page(src, st):
    e = html.escape
    its = "".join(f"<article><h3><a href='{e(i['link'])}'>{e(i['title'])}</a></h3><small>{i['date'][:10]}</small>{i['desc']}</article>" for i in st["items"][:40]) or "<p>Nothing yet.</p>"
    rows = ""
    for s in sorted(src, key=lambda s: (s["region"], s["pay"], s["name"])):
        p = st["pages"][s["url"]]
        stat = "Can't read: "+p["error"] if p["fails"] else ("Dates posted" if p.get("upcoming") else "No upcoming dates found")
        mi = f" · {miles(s['lat'], s['lon']):.0f} mi" if s["region"] == "los-angeles" else ""
        rows += f"<li><a href='{e(s['url'])}'>{e(s['name'])}</a><small>{e(s['city'])}{mi} · {e(stat)}</small><small>{'Pays' if s['pay']=='confirmed' else 'Pay unconfirmed'}: {e(s['pay_basis'])}</small></li>"
    open("site/index.html","w",encoding="utf-8").write(f"""<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Theater casting feed</title>
<link rel=alternate type="application/rss+xml" href=all.xml><style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui;max-width:42rem;margin:auto;padding:1.25rem}}small{{display:block;opacity:.75;font-size:.85rem}}article,.w li{{border-top:1px solid #8885;padding:.8rem 0}}h3{{margin:0;font-size:1.05rem}}.w{{list-style:none;padding:0}}article ul{{padding-left:1.2rem;margin:.4rem 0}}article p{{margin:.4rem 0}}li{{overflow-wrap:anywhere}}</style>
<h1>Theater casting feed</h1><p>Last checked {NOW.astimezone(ZoneInfo("America/Los_Angeles")):%b %d, %Y, %I:%M %p} Pacific. <a href=all.xml>RSS feed</a></p><h2>Latest</h2>{its}<h2>Pages watched</h2><ul class=w>{rows}</ul></html>""")

if __name__ == "__main__": main()

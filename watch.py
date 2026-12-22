"""Checks each theater page in sources.json, writes RSS feeds plus index.html to site/.
A page's text is compared with the last good copy in state.json; new text becomes a feed item."""
from concurrent.futures import ThreadPoolExecutor
import difflib, hashlib, html, json, os, re, sys, time
from datetime import datetime, timedelta, timezone, date
from email.utils import format_datetime
from math import radians, sin, cos, asin, sqrt
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup
import rolefilter as rf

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

DAY = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s*$", re.I)
NUMDATE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)(?!\d)")
VAGUE = re.compile(r"\b(will be|to be) (announc|post)|\bstay tuned\b|\bcheck back\b|\bhave (now )?(completed|concluded|closed)|\bare (now )?closed\b|response by", re.I)
OTHERJOB = re.compile(r"^(directors?|stage manage\w*|design\w*|crew|intern\w*|technic\w*|production|staff|administrat\w*|youth|teen)\b[\w &/-]{0,30}\b(calls?|applications?|positions?|jobs?|openings?|auditions?)\b", re.I)

def dates(line):
    for m in DATE.finditer(line):
        mo = MON.index(m[1][:3].lower()) + 1
        wd = DAY.search(line[:m.start()])
        for d in (m[2], m[3]):
            if not d: continue
            try:
                if m[4]: yield date(int(m[4]), mo, int(d))
                else:
                    near = [date(TODAY.year+k, mo, int(d)) for k in (-1, 0, 1)]
                    if wd and d == m[2]:  # "Friday, February 20" pins down the year
                        near = [x for x in near if x.strftime("%a").lower() == wd[1].lower()[:3]] or near
                    best = min(near, key=lambda x: abs((x-TODAY).days))
                    # with no year or weekday to go on, a date months ahead is more likely an old notice
                    if not (wd or (best-TODAY).days <= 75): best = best.replace(year=best.year-1)
                    yield best
            except ValueError: pass
    for m in NUMDATE.finditer(line):
        try: yield date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[1]), int(m[2]))
        except ValueError: pass
    for m in MONTH.finditer(line):  # "mid-March 2027" counts until the month is over
        yield date(int(m[2]), MON.index(m[1][:3].lower()) + 1, 28)

def upcoming(lines, past=False):
    """Lines giving a date from today on, on or just under an audition/deadline heading."""
    hits, ctx, title, off = [], 0, "", False
    for n, l in enumerate(lines):
        if rf.SECTION.search(l): title = l if len(l) > 45 else f"{l} {lines[n+1] if n+1 < len(lines) else ''}"
        if len(l) < 60 and OTHERJOB.search(l): off = True
        elif len(l) < 60 and re.search(r"audition|casting|actors", l, re.I): off = False
        if off: continue
        if CALL.search(l): ctx = 3
        elif re.search(r"perform|rehears|opening|closing|tech", l, re.I): ctx = 0
        if VAGUE.search(l): continue
        ds = list(dates(l)) if ctx else []
        if ds and (all(d < TODAY for d in ds) if past else any(d >= TODAY for d in ds)) and not re.match(r"(first )?(performance|rehearsal|preview|opening|closing)", l, re.I):
            hits.append(f"{title}: {l}" if title and len(l) < 60 and title != l else l)
        ctx = max(0, ctx-1)
    return hits

held = []  # notices that match but fail the housing/pay gate

def report(s, lines, old, first, cfg):
    """Feed items for each notice on the page that is new (or dated ahead, on a first check) and passes the filters."""
    out = []
    for sec in rf.sections(lines):
        up = upcoming(sec)
        added = [l for l in sec if l not in old and len(l) > 3 and not (len(l) > 40 and not DATE.search(l) and difflib.get_close_matches(l, old, 1, 0.97))]
        if not added: continue
        # on a first check, a list of open roles also counts if the show itself is still ahead
        later = any(int(y) * 12 + MON.index(m[:3].lower()) > TODAY.year * 12 + TODAY.month - 1 for l in sec for m, y in MONTH.findall(l)) or \
            any(m[4] and d > TODAY for l in sec for m in DATE.finditer(l) for d in dates(l))
        # audition dates given, but all of them gone: the page just hasn't been cleaned up
        if not up and upcoming(sec if first else added, past=True): continue
        if first and not up and not (later and rf.roles(sec, cfg)): continue
        if any(re.search(rf"\b{re.escape(t)}\b", l, re.I) for t in cfg.get("already_auditioned", []) for l in added): continue
        # if the new text describes roles, judge those roles only, not older ones still on the page
        verdict = rf.judge(added if not first and rf.roles(added, cfg) else sec, cfg)
        if verdict is None: continue
        hits, described = verdict
        if first and not up and not hits: continue
        if s["region"] in cfg["regions_needing_housing_or_high_pay"] and not rf.gate(lines, s, cfg):
            held.append(dict(theater=s["name"], link=s["url"], region=s["region"], roles=hits[:6])); continue
        if hits: body = ["Role: " + h for h in hits] + (up or ["No audition date found. Check that it's still open."])
        elif first or any(CALL.search(l) or ACT.search(l) or list(dates(l)) for l in added):
            body = ["No role ages or genders listed. Check the page."] + (up if first else [l for l in added if not rf.musical_line(l)])
            if len(body) == 1: continue
        else: continue
        name = len(sec[0]) < 100 and rf.SECTION.search(sec[0]) and (sec[0] if len(sec[0]) > 45 or len(sec) < 2 else f"{sec[0]} {sec[1]}")
        what = f"{len(hits)} matching role{'s' * (len(hits) != 1)}" if hits else "new notice, roles not listed"
        out.append(item(s, "roles" if hits else "unspecified", f"{s['name']}: {what}" + (f" ({name})" if name else ""), body))
    return out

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

def board(s, p, cfg):
    """A listings board: open each new listing and judge it on its own page."""
    from urllib.parse import urljoin
    try: r = requests.get(s["url"], headers=UA, timeout=40)
    except requests.RequestException as e: return None, type(e).__name__
    if r.status_code != 200: return None, f"HTTP {r.status_code}"
    soup, links = BeautifulSoup(r.text, "html.parser"), {}
    for a in soup.find_all("a", href=True):
        u = urljoin(r.url, a["href"]).split("#")[0]
        if re.search(s["listing"], u) and len(a.get_text(strip=True)) > 5: links.setdefault(u, a)
    if not links: return None, "no listings found on the board"
    seen, out = set(p.get("seen", [])), []
    for u, a in list(links.items())[:60]:
        if u in seen: continue
        row = a.find_parent("tr"); row = re.sub(r"\s+", " ", row.get_text(" ", strip=True)) if row else ""
        ds = [d for d in dates(row)]
        if ds and max(ds) < TODAY: seen.add(u); continue
        lines, err = fetch(u); time.sleep(2)
        if lines is None: continue
        seen.add(u)
        if re.search(s.get("skip_text", "$^"), " ".join(lines), re.I): continue
        v = rf.judge([a.get_text(" ", strip=True)] + lines, cfg)
        if v is None: continue
        hits, _ = v
        pay = [l for l in lines if re.search(r"pay (rate|type)", l, re.I)][:2]
        body = (["Role: " + h for h in hits] or ["No role ages or genders listed. Check the page."]) + pay + ([f"Deadline: {max(ds):%b %-d, %Y}"] if ds else [])
        i = item(dict(s, url=u), "roles" if hits else "unspecified", f"{s['name']}: {a.get_text(' ', strip=True)[:120]}", body)
        out.append(i)
    p.update(lines=[], seen=sorted(seen & set(links)), fails=0, error="", match=bool(out) or p.get("match", False))
    return out, ""

def digest(st):
    """all.xml gets at most one item per day, holding everything not sent yet. Email tools send one message per item."""
    day, sent = TODAY.isoformat(), set(st.get("sent", []))
    waiting = [i for i in st["items"] if i["id"] not in sent]
    done = st.setdefault("digests", [])
    if waiting and not any(d["day"] == day for d in done):
        n = len(waiting)
        desc = "<hr>".join(f"<h3><a href=\"{html.escape(i['link'])}\">{html.escape(i['title'])}</a></h3>{i['desc']}" for i in waiting)
        done.insert(0, dict(id="digest-" + day, day=day, region="all", kind="digest", link=(BASE or "https://example.com") + "/",
            title=f"{n} new audition notice{'s' * (n != 1)}: {TODAY:%b} {TODAY.day}", desc=desc, date=NOW.isoformat()))
        st["sent"] = (st.get("sent", []) + [i["id"] for i in waiting])[-1000:]
    st["digests"] = done[:30]
    return st["digests"]

def main():
    src = json.load(open("sources.json", encoding="utf-8"))
    cfg = json.load(open("filters.json", encoding="utf-8"))
    st = json.load(open("state.json", encoding="utf-8")) if os.path.exists("state.json") else {"pages": {}, "items": []}
    sig = json.dumps(cfg, sort_keys=True)
    if st.get("filters") != sig:  # filters changed: rebuild the list from scratch
        st = {"pages": {}, "items": [], "filters": sig, "digests": st.get("digests", []), "sent": st.get("sent", [])}
    new, watched = [], [s for s in src if not s.get("skip")]
    pages = [s["url"] for s in watched if s["mode"] != "board"]
    with ThreadPoolExecutor(6) as pool:  # different sites, so a few at a time is still gentle on each
        got = dict(zip(pages, pool.map(fetch, pages)))
    for s in watched:
        p = st["pages"].setdefault(s["url"], {"lines": None, "fails": 0})
        if s["mode"] == "board":
            found, err = board(s, p, cfg)
            if found is None: p["fails"] += 1; p["error"] = err; print(f"FAIL  {s['name']}: {err}")
            else: new += found; print(f"ok    {s['name']}: {len(p['seen'])} listings, {len(found)} matching notices")
            continue
        lines, err = got[s["url"]]
        if lines and p["lines"] and len(" ".join(lines)) < 0.2*len(" ".join(p["lines"])) and p["fails"] < 2:
            lines, err = None, "page suddenly much shorter; rechecking next run"
        if lines is None:
            p["fails"] += 1; p["error"] = err
            print(f"FAIL  {s['name']}: {err}"); continue
        if s["mode"] == "casting":
            lines = [l for i, l in enumerate(lines) if any(ACT.search(k) or rf.roles([k], cfg) for k in lines[max(0,i-2):i+3])]
        first, old = p["lines"] is None, set(p["lines"] or [])
        found = report(s, lines, old, first, cfg)
        new += found
        p.update(lines=lines, fails=0, error="", checked=NOW.isoformat(), match=bool(found) or (p.get("match", False) and set(lines) == old))
        print(f"ok    {s['name']}: {'first check' if first else str(len(set(lines)-old))+' new lines'}, {len(found)} matching notices")
    seen = {i["id"] for i in st["items"]}
    st["items"] = [i for i in new if i["id"] not in seen] + st["items"]
    cut = (NOW - timedelta(days=120)).isoformat()
    st["items"] = [i for i in st["items"] if i["date"] > cut][:300]
    json.dump(st, open("state.json","w",encoding="utf-8"), indent=1, ensure_ascii=False)
    os.makedirs("site", exist_ok=True)
    rss("Theater Casting: Daily Digest", digest(st), "all.xml")
    for r in sorted({s["region"] for s in watched}):
        rss(f"Theater Casting: {r.replace('-', ' ').title()}", [i for i in st["items"] if i["region"] == r], f"{r}.xml")
    st["held"] = held + [h for h in st.get("held", []) if h["link"] not in {x["link"] for x in held}]
    json.dump(st, open("state.json","w",encoding="utf-8"), indent=1, ensure_ascii=False)
    page(src, st, cfg)
    ok = sum(st["pages"][s["url"]]["fails"] == 0 for s in watched)
    print(f"{ok}/{len(watched)} pages read, {len(new)} new items")
    if ok < len(watched)/2: sys.exit("More than half the pages failed")

def page(src, st, cfg):
    e = html.escape
    its = "".join(f"<article><h3><a href='{e(i['link'])}'>{e(i['title'])}</a></h3><small>{i['date'][:10]}</small>{i['desc']}</article>" for i in st["items"][:40]) or "<p>No matching roles right now.</p>"
    names = {"los-angeles": "Los Angeles", "pacific-northwest": "Pacific Northwest", "new-york": "New York"}
    label = lambda r: names.get(r, r.replace("-", " ").title())
    out = []
    for r in dict.fromkeys(s["region"] for s in src):
        group, rows = sorted((s for s in src if s["region"] == r), key=lambda s: (s["pay"], s["name"])), ""
        for s in group:
            p = st["pages"].get(s["url"], {"fails": 0})
            stat = "Can't read: "+p["error"] if p["fails"] else ("Matching notice" if p.get("match") else "Nothing matching")
            if s.get("skip"): stat = "Not watched: " + s["skip"]
            mi = f" · {miles(s['lat'], s['lon']):.0f} mi" if "lat" in s else ""
            rows += f"<li><a href='{e(s['url'])}'>{e(s['name'])}</a><small>{e(s['city'])}{mi} · {e(stat)}</small><small>{'Pays' if s['pay']=='confirmed' else 'Pay unconfirmed'}: {e(s['pay_basis'])}</small></li>"
        note = " Only shows roles with housing or high pay." if r in cfg["regions_needing_housing_or_high_pay"] else ""
        out.append(f"<details><summary>{e(label(r))} ({sum(not s.get('skip') for s in group)})</summary><p><a href={r}.xml>RSS for this region</a>.{note}</p><ul class=w>{rows}</ul></details>")
    rows = "".join(out)
    if st.get("held"):
        rows = "<h2>Held back</h2><p>These match on role, but the page doesn't show housing or pay of $" + f"{cfg['high_pay_per_week']:,}" + "+ a week.</p><ul class=w>" + "".join(f"<li><a href='{e(h['link'])}'>{e(h['theater'])}</a><small>{e('; '.join(x[:90] for x in h['roles']) or 'Roles not listed')}</small></li>" for h in st["held"]) + "</ul>" + rows
    open("site/index.html","w",encoding="utf-8").write(f"""<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Theater casting feed</title>
<link rel=alternate type="application/rss+xml" href=all.xml><style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui;max-width:42rem;margin:auto;padding:1.25rem}}small{{display:block;opacity:.75;font-size:.85rem}}article,.w li{{border-top:1px solid #8885;padding:.8rem 0}}details{{border-top:1px solid #8885;padding:.7rem 0}}summary{{cursor:pointer;font-weight:600}}h3{{margin:0;font-size:1.05rem}}.w{{list-style:none;padding:0}}article ul{{padding-left:1.2rem;margin:.4rem 0}}article p{{margin:.4rem 0}}li{{overflow-wrap:anywhere}}</style>
<h1>Theater casting feed</h1><p>Last checked {NOW.astimezone(ZoneInfo("America/Los_Angeles")):%b %d, %Y, %I:%M %p} Pacific. <a href=all.xml>RSS feed</a></p><p>Showing roles for men {cfg["age_min"]}–{cfg["age_max"]}, Caucasian or open ethnicity{", no musicals" if cfg["exclude_musicals"] else ""}.</p><h2>Latest</h2>{its}<h2>Pages watched</h2>{rows}</html>""")

if __name__ == "__main__": main()

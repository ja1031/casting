"""Decides which audition notices match filters.json. Works role by role."""
import re
AGE = re.compile(r"(?<![\d$/.:-])(\d\d)\s*('?s)?\s*(?:-|–|—|to)\s*(?:early |mid |late )?(\d\d)\s*('?s)?(?![\d:/])|(?<![\d$/.:-])(\d\d)\s*(\+|'?s\b|and (?:up|over|older))", re.I)
PLAYS = re.compile(r"to (?:play|portray|appear|read)(?: as)?\s+(?:an? )?(\d\d)", re.I)
M = re.compile(r"\b(males?|man|men|he/him|male.identifying)\b", re.I)
F = re.compile(r"\b(females?|wom[ae]n|girls?|she/her|non.?binary)\b", re.I)
ANYG = re.compile(r"(any|all|open|either)[ -](gender|sex)|gender[ -](open|flexible|neutral)|genders? any", re.I)
WHITE = re.compile(r"\bcaucasian\b|\bwhite\b(?! (collar|noise|house))|\b(any|all|open|every|various)\b[ -]*(race|ethnic|background)|(race|ethnicit(y|ies))\W*(open|any|all|flexible|not specified)|\bethnically (open|diverse|ambiguous)", re.I)
OTHER = re.compile(r"\bblack\b(?! (comedy|humou?r|box|belt|tie|market|sheep))|\bafrican|\basian\b|\blatin[aoxe]\b|\bhispanic\b|\bmexican|\bfilipin|\bchinese\b|\bjapanese\b|\bkorean\b|\bvietnamese\b|\bindian\b|\bnative american\b|\bindigenous\b|\bmiddle eastern\b|\bMENA\b|\bpacific islander\b|\bbipoc\b|\b(person|people|actors?|man|men) of colou?r\b|\bpuerto rican\b|\bcuban\b|\barab\b", re.I)
NOTROLE = re.compile(r"\$|\b\d{1,2}(:\d\d)?\s*[ap]\.?m\b|\d{3}-\d{4}|\bbars?\b|\bhours?\b|\bminutes?\b|\b(jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.? \d", re.I)
NAMED = re.compile(r"^[^:()]{2,60}\s*[:(–—]|^[^,.]{2,45} - ")
MUSICAL = re.compile(r"\bmusicals?\b(?! (theat|chairs))|\blyrics\b|\bmusic (and lyrics |& lyrics )?by\b|\bvocal call\b|\bmusical direct|\bopera\b", re.I)
SEASON = re.compile(r"\bseason\b|\brepertory\b|\bfestival\b|\bgeneral auditions?\b", re.I)
TITLES = re.compile(r"\b(anything goes|bridges of madison county|wedding singer|cabaret|west side story|prince of egypt|school of rock|kimberly akimbo|little shop of horrors|dear evan hansen|hairspray|les mis[eé]rables|sweeney todd|into the woods|a chorus line|grease|guys and dolls|my fair lady|oklahoma!?|the sound of music|the king and i|south pacific|the music man|mamma mia!?|the little mermaid|beauty and the beast|legally blonde|kinky boots|the producers|spamalot|jesus christ superstar|evita|joseph and the amazing|fiddler on the roof|rock of ages|jersey boys|dreamgirls|the color purple|in the heights|next to normal|spring awakening|avenue q|sunday in the park|pippin|godspell|newsies|hadestown|side show|catch me if you can|matilda|shrek|the addams family|mary poppins|singin.? in the rain|42nd street|hello,? dolly!?|funny girl|damn yankees|bye bye birdie|ragtime|the last five years)\b", re.I)
# Everyday words: only a title when they are the whole line
ALONE = re.compile(r"^\W*(?:auditions?(?: for)?|now casting for|casting call)?\W*(chicago|rent|company|once|waitress|annie|frozen|assassins|carousel|gypsy|peter pan)\W*$", re.I)
SECTION = re.compile(r"now casting for|^(auditions?|casting call|audition notice)\s*(notice)?\s*(for\b|:)\s*\S", re.I)

def ages(s):
    p = PLAYS.search(s)
    if p: return [(int(p[1]), int(p[1]))]
    out = []
    for m in AGE.finditer(s):
        if m[5]:
            a = int(m[5]); r = (a, a+9 if "s" in m[6].lower() and "+" not in m[6] and a % 10 == 0 else 99)
        else:
            r = (int(m[1]), int(m[3]) + (9 if m[4] and int(m[3]) % 10 == 0 else 0))
        if 1 < r[0] <= r[1]: out.append(r)
    return out

def male_ok(s):
    if ANYG.search(s): return True
    f, m = F.search(s), M.search(s)
    if not f: return True
    if not m: return False
    return m.start() < f.start() or m.start() - f.end() < 8

def roles(lines, cfg):
    """[(text, matches)] for every line that reads like a role description."""
    out = []
    for i, l in enumerate(lines):
        head = l[:160]
        if len(l) < 4 or NOTROLE.search(head): continue
        g = bool(M.search(head) or F.search(head) or ANYG.search(head))
        nxt = lines[i+1] if i+1 < len(lines) else ""
        if g and not ages(head) and len(l) < 40 and len(nxt) < 40 and ages(nxt) and not NOTROLE.search(nxt): head += ", " + nxt
        a, named = ages(head), bool(NAMED.match(l))
        starts = bool(re.match(r"\W*((male|female|man|woman|any gender|all genders)\b)", l, re.I))
        if not ((g and (a or named or starts)) or (a and (named or OTHER.search(head) or WHITE.search(head)))): continue
        ok = (male_ok(head) if cfg["gender"] == "male" else True) \
            and (not a or any(lo <= cfg["age_max"] and hi >= cfg["age_min"] for lo, hi in a)) \
            and (not OTHER.search(head) or bool(WHITE.search(head)) or not cfg["ethnicity"])
        name = lines[i-1].rstrip(": ") if i and not named and len(lines[i-1]) < 45 and not NOTROLE.search(lines[i-1]) else ""
        out.append((f"{name}: {head}" if name else l[:220], ok))
    return out

def sections(lines):
    out = [[]]
    for l in lines:
        if SECTION.search(l) and out[-1]: out.append([])
        out[-1].append(l)
    return out

def musical_line(l):
    if ALONE.match(l): return True
    parts = [p.strip() for p in l.split(",") if p.strip()]
    return len(l) < 160 and bool(TITLES.search(l)) and all(TITLES.search(p) or not p[:1].isupper() for p in parts)

def judge(section, cfg):
    """None = leave out. Otherwise (matching roles, True if the notice describes roles)."""
    r = roles(section, cfg); hit = [t for t, ok in r if ok]
    if cfg["exclude_musicals"]:
        season = any(SEASON.search(l) for l in section)
        titled = any(musical_line(l) and len(l) < 60 for l in section[:4])
        if titled or (any(MUSICAL.search(l) for l in section) and not (season and hit)): return None
    if r: return (hit, True) if hit else None
    return ([], False) if cfg["include_notices_without_role_details"] else None

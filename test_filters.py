import json, rolefilter as rf
cfg = json.load(open("filters.json"))
T = [("Male, 45-65, Any Ethnicity",1),("Female, 20-35, Any Ethnicity",0),("Hamlet: Male, 20s-30s",1),("JOHN (Male identifying, mid-30s, White): A former golden boy",1),
("Don Jose - 40s - 50s, Mexican, male",0),("Professor Zeiss - 40s - 60s, German, male",1),("Horatio: any gender, 18+",1),("Lear: Man, 70s",0),("BOY: Male, 18+ to play 16",0),
("KING: Male, 30-50, Black",0),("KING: Male, 30-50, Black or White",1),("Rachel Crabbe (20s-30s) The first guvnor, a woman in disguise",0),("PRINCESS OF FRANCE: (Female, to play late 30s - 50s)",0),
("MALE TOWNSPEOPLE (30s – 50s, tenor)",1),("Nurse: female or male, 40-60",1),("ANYBODYS: (female or non-binary actor) A spunky tomboy",0),("Macbeth: Male, 25 to 35, all ethnicities",1),("Actor, 51-60, male",0)]
for t, want in T:
    r = rf.roles([t], cfg); assert r and r[0][1] == bool(want), (t, r)
for t in ("$17.40/hour for 10-25 hours per week","Call 323-876-9020","Sides: 24–32 bars","Callbacks: 11/22- 10:30 AM- 1 PM","February 8, 2027"): assert not rf.roles([t], cfg), t
J = lambda *l: rf.judge(list(l), cfg)
assert J("AUDITIONS: SWEENEY TODD","Todd: Male, 35-50") is None
assert J("The Big Show","Lyrics: A. Person","Joe: Male, 35-50") is None
assert J("2027 Season: three plays and one musical","Joe: Male, 35-50")[0]
assert J("AUDITIONS: THE CRUCIBLE","Open call Feb. 8") == ([], False)
assert J("AUDITIONS: THE CRUCIBLE","Abigail: Female, 18-25") is None
assert J("AUDITIONS: THE CRUCIBLE","Proctor: Male, 35-45")[0]
assert J("AUDITIONS: CHICAGO","Billy: Male, 35-50") is None
assert J("Company Auditions","Proctor: Male, 35-45")[0]

import watch
S = dict(name="T", city="X", url="u", region="r", pay="unconfirmed", pay_basis="", mode="all")
old = ["The Counter","Audition dates: January 4, 2099","Paul:","Male, 45-65, Any Ethnicity"]
R = lambda new: watch.report(S, old + new, set(old), False, cfg)
assert watch.report(S, old, set(), True, cfg) == []                       # already auditioned
assert R(["Medea","Auditions March 3, 2099","Medea:","Female, 30-45"]) == []   # new show, no match
x = R(["Medea","Auditions March 3, 2099","Jason:","Male, 35-50, White"])
assert len(x) == 1 and "Jason" in x[0]["desc"] and "Paul" not in x[0]["desc"]
assert "roles not listed" in R(["Auditions for our spring play: March 3, 2099"])[0]["title"]

for l, ok in [("Kenneth: Male, 38, Black/African American",0),("CLAY: Male mid 40\u2019s \u2013 60\u2019s. Any ethnicity.",1),("Karl \u2013 man, 40s-60s. This role has been precast.",0)]:
    assert rf.roles([l], cfg)[0][1] == bool(ok), l
for l in ("Dog Man: The Musical","A' was a merry man \u2014 took up the child."): assert not rf.roles([l], cfg), l
G = lambda *l, **s: rf.gate(list(l), s, cfg)
assert G("Housing is provided for out-of-state artists") and G("$1,213 weekly minimum (LORT B)") and G("We provide housing and transportation for actors")
assert not G("Housing and transportation are not provided.","$700.00/week") and not G("STC is unable to provide housing") and not G("$889 weekly minimum") and not G("Seeking actors")
assert not G("$9,500 for 15 weeks") and G("Auditions soon", housing=True)
assert rf.judge(["Auditions Feb 3","There is no pay.","Joe: Male, 40s"], cfg) is None
D = lambda l: list(watch.dates(l))
import datetime; watch.TODAY = datetime.date(2026,12,22)
assert D("Friday, February 20th")[0].year == 2026 and D("January 6")[0].year == 2027 and D("April 27th")[0].year == 2026
assert watch.upcoming(["Director Call","Applications must be submitted by December 31st, 2026","Auditions","Audition dates: January 9, 2027"]) == ["Audition dates: January 9, 2027"]
late = ["Audition dates: Tuesday, 7/21/2026","Spain","Rehearsals begin January 2099","Joris: Man, 30s"]
assert watch.report(S, late, set(), True, cfg) == [] and watch.report(S, ["Open roles","Performances January 2099","Joris: Man, 30s"], set(), True, cfg)
N = dict(S, region="new-england")
watch.held.clear(); assert watch.report(N, ["Auditions January 9, 2099","Joe: Male, 35-50"], set(), True, cfg) == [] and watch.held
assert watch.report(N, ["Auditions January 9, 2099","Housing provided","Joe: Male, 35-50"], set(), True, cfg)
# listings board
class R0: status_code=200; url="https://b.org/"; text="<table><tr><td>2027 Mainstage</td><td><a href='/auditions/a/'>2027 Mainstage</a></td><td>January 5, 2099</td></tr><tr><td><a href='/auditions/b/'>Student film gig</a></td></tr><tr><td><a href='/auditions/c/'>Old listing here</a></td><td>January 5, 2020</td></tr></table>"
rg, ff, sl = watch.requests.get, watch.fetch, watch.time.sleep
watch.requests.get = lambda *a, **k: R0; watch.time.sleep = lambda x: 0
watch.fetch = lambda u: (["Joe: Male, 35-50","Pay Rate: $500"] if "/a/" in u else ["Pay Rate: non-paid"], "")
B, P = dict(S, url="https://b.org/", mode="board", listing=r"b\.org/auditions/[^/]+/?$"), {}
o, _ = watch.board(B, P, cfg); assert len(o) == 1 and "Mainstage" in o[0]["title"] and "$500" in o[0]["desc"]
o, _ = watch.board(B, P, cfg); assert o == []
watch.requests.get, watch.fetch, watch.time.sleep = rg, ff, sl
I = lambda k: dict(id=k, title=k, link="u", desc="d", date="2026-01-01")
q = {"items": [I("a"), I("b")]}
assert len(watch.digest(q)) == 1 and q["digests"][0]["title"].startswith("2 new")
q["items"].insert(0, I("c")); assert len(watch.digest(q)) == 1 and "c" not in q["sent"]   # same day: held
watch.TODAY += datetime.timedelta(days=1); assert len(watch.digest(q)) == 2 and q["digests"][0]["title"].startswith("1 new")
watch.TODAY += datetime.timedelta(days=1); assert len(watch.digest(q)) == 2                # nothing new: no item
print("filters ok")

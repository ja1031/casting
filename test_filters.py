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
print("filters ok")

"""MannaCrew AI — MVP backend (V1.0)
Flow: Register -> CV -> AI Interview -> Verified Interview Report -> Verified Profile -> Employer Search -> Hiring Request
Run:  uvicorn app:app --reload      (see README.md)
"""
import os, json, sqlite3, time, re, uuid
from contextlib import closing
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import requests as httpx

DB = os.environ.get("MC_DB", "mannacrew.db")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
MODEL = os.environ.get("MC_MODEL", "claude-sonnet-4-6")

KITCHEN = ["Commis 1","Commis 2","Chef de Partie (CDP)","Sous Chef","Head Chef"]
SERVICE = ["Steward","Senior Steward","Captain","Supervisor","Restaurant Manager"]

app = FastAPI(title="MannaCrew AI MVP")

# ─────────────────────────── db ───────────────────────────
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init():
    with closing(db()) as con, con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS candidates(
          id TEXT PRIMARY KEY, name TEXT, phone TEXT, role TEXT, city TEXT,
          exp INTEGER, org TEXT, summary TEXT, status TEXT, report TEXT, ts INTEGER);
        CREATE TABLE IF NOT EXISTS interviews(
          id TEXT PRIMARY KEY, cand_id TEXT, convo TEXT, answers INTEGER, mode TEXT, done INTEGER);
        CREATE TABLE IF NOT EXISTS hires(
          id TEXT PRIMARY KEY, cand_id TEXT, cand_name TEXT, role TEXT, org TEXT,
          contact TEXT, start TEXT, msg TEXT, status TEXT, ts INTEGER);
        """)
    seed()

def seed():
    with closing(db()) as con, con:
        if con.execute("SELECT COUNT(*) c FROM candidates").fetchone()["c"] > 0:
            return
        demo = [
          ("Rahul Sharma","Chef de Partie (CDP)","Bengaluru",5,"Continental fine dining",
           dict(overall=92,communication=90,experience_match=88,leadership=84,
                domain_label="Food Safety & Hygiene",domain_value=93,
                strengths=["Inventory","Team management","Indian cuisine","Grill section"],
                needs_improvement=["Continental sauces"],confidence="High",
                recommendation="Suitable for CDP — ready for a busy à la carte section.")),
          ("Priya Nair","Sous Chef","Bengaluru",8,"5-star banquet kitchens",
           dict(overall=89,communication=91,experience_match=90,leadership=88,
                domain_label="Food Safety & Hygiene",domain_value=95,
                strengths=["Banquet volume","Menu planning","HACCP","Team leadership"],
                needs_improvement=["Costing depth"],confidence="High",
                recommendation="Suitable for Sous Chef — strong leadership in high-volume operations.")),
          ("Arjun Patel","Captain","Mumbai",6,"Premium casual dining",
           dict(overall=87,communication=92,experience_match=85,leadership=86,
                domain_label="Service Standards",domain_value=90,
                strengths=["Guest handling","Upselling","POS systems","Team briefing"],
                needs_improvement=["Wine knowledge"],confidence="High",
                recommendation="Suitable for Captain — polished guest-facing service.")),
          ("Sneha Reddy","Commis 2","Hyderabad",2,"Cloud kitchen operations",
           dict(overall=84,communication=82,experience_match=86,leadership=74,
                domain_label="Food Safety & Hygiene",domain_value=88,
                strengths=["Prep discipline","Speed","South Indian cuisine"],
                needs_improvement=["Plating finesse","Continental basics"],confidence="Medium",
                recommendation="Suitable for Commis 2 — dependable, fast, coachable.")),
          ("Mohammed Irfan","Steward","Bengaluru",1,"QSR & café service",
           dict(overall=81,communication=84,experience_match=78,leadership=72,
                domain_label="Service Standards",domain_value=86,
                strengths=["Punctuality","Table service basics","Multilingual"],
                needs_improvement=["Fine-dining etiquette"],confidence="Medium",
                recommendation="Suitable for Steward — strong fundamentals, quick learner.")),
          ("Kavya Menon","Restaurant Manager","Chennai",9,"Multi-outlet management",
           dict(overall=91,communication=93,experience_match=92,leadership=94,
                domain_label="Service Standards",domain_value=92,
                strengths=["P&L ownership","Rostering","Vendor management","Training teams"],
                needs_improvement=["Delivery-channel ops"],confidence="High",
                recommendation="Suitable for Restaurant Manager — proven multi-outlet operator.")),
        ]
        for name,role,city,exp,org,rep in demo:
            con.execute("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (f"seed-{uuid.uuid4().hex[:8]}",name,"",role,city,exp,org,org,"verified",
               json.dumps(rep),int(time.time()*1000)))

init()

# ─────────────────────────── models ───────────────────────────
class Register(BaseModel):
    name: str; phone: str; role: str; city: str; exp: int
    org: str = ""; summary: str = ""

class Answer(BaseModel):
    interview_id: str; text: str

class Hire(BaseModel):
    cand_id: str; org: str; contact: str
    position: str = ""; start: str = ""; msg: str = ""

# ─────────────────────────── AI helpers ───────────────────────────
def sys_prompt(c):
    kitchen = c["role"] in KITCHEN
    return (f"You are MannaCrew AI's structured interviewer for hospitality hiring in India. "
      f"You are interviewing {c['name']} for the role of {c['role']} in {c['city']}. "
      f"They report {c['exp']} years of experience"
      + (f" (currently/last at {c['org']})" if c['org'] else "") + ". "
      f"CV summary: \"{c['summary'] or 'not provided'}\".\n\n"
      "Conduct a warm, professional interview of EXACTLY 5 questions, one at a time: "
      "(1) experience & responsibilities; (2) role-specific technical; "
      f"(3) {'food safety & hygiene' if kitchen else 'service standards & guest handling'}; "
      "(4) teamwork under pressure; (5) situational judgment. "
      "Rules: one question per message, 1-3 sentences, simple English. Briefly acknowledge "
      "the previous answer before the next question. Never give scores mid-interview. "
      f"After answer 5, reply EXACTLY: \"INTERVIEW_COMPLETE — Thank you, {c['name'].split()[0]}. "
      "Your interview is done and your report is being prepared.\" and nothing else.")

def call_claude(messages, system):
    r = httpx.post("https://api.anthropic.com/v1/messages",
        headers={"x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={"model": MODEL, "max_tokens": 1000, "system": system, "messages": messages},
        timeout=60)
    r.raise_for_status()
    return "\n".join(b["text"] for b in r.json()["content"] if b["type"] == "text").strip()

def demo_questions(c):
    kitchen = c["role"] in KITCHEN
    return [
      f"Tell me about your experience so far, and what you handle in a typical shift as a {c['role']}.",
      ("Walk me through how you run your section during a busy service — how do you plan your "
       "mise en place and your priorities?") if kitchen else
      ("Walk me through how you handle a full section during peak hours — how do you prioritise "
       "tables and guest requests?"),
      ("What food safety and hygiene practices do you follow every day? For example, how do you "
       "store, label and check food to avoid contamination?") if kitchen else
      ("What service standards do you follow from greeting to billing? And how do you handle a "
       "guest complaint about their food?"),
      "Tell me about a time your team was under real pressure during a shift. What went wrong, and what did you do?",
      ("It's Saturday night, two team members haven't shown up, and a 40-cover booking has just "
       "walked in. What do you do in the first 15 minutes?") if kitchen else
      ("A guest says their order is wrong and is getting loud in front of other tables, and the "
       "kitchen is backed up. What do you do?"),
    ]

def demo_report(c, answers):
    text = " ".join(answers).lower()
    words = sum(len(a.split()) for a in answers)
    avg = words / max(1, len(answers))
    kitchen = c["role"] in KITCHEN
    hit = lambda p: re.search(p, text) is not None
    comm = min(92, round(68 + avg * 0.9))
    expm = min(93, round(70 + min(10, c["exp"]) * 1.4 + (4 if re.search(r"\d", text) else 0)))
    lead = min(93, 70 + (9 if hit(r"team|staff|brief|train|help|delegat|assign") else 0)
                     + (5 if hit(r"calm|pressure|priorit") else 0))
    dom = min(95, 70 + ((14 if hit(r"fssai|haccp|hygien|temperature|label|fifo|sanit|glove|storage") else 4)
              if kitchen else
              (14 if hit(r"greet|apolog|complaint|guest|bill|upsell|listen") else 4)))
    overall = round(comm*.25 + expm*.3 + lead*.15 + dom*.3)
    strengths = []
    if kitchen:
        for p,s in [(r"fssai|haccp|hygien|label|fifo","Food safety discipline"),
                    (r"mise|prep|section","Section management"),
                    (r"team|staff|help","Team player"),
                    (r"inventory|stock|order","Inventory awareness")]:
            if hit(p): strengths.append(s)
    else:
        for p,s in [(r"guest|complaint|apolog","Guest handling"),
                    (r"priorit|section|table","Floor management"),
                    (r"team|brief","Team coordination"),
                    (r"upsell|recommend","Upselling")]:
            if hit(p): strengths.append(s)
    for d in ["Reliability","Willingness to learn","Clear communication"]:
        if len(strengths) >= 3: break
        strengths.append(d)
    return dict(overall=overall, communication=comm, experience_match=expm, leadership=lead,
        domain_label="Food Safety & Hygiene" if kitchen else "Service Standards", domain_value=dom,
        strengths=strengths[:4],
        needs_improvement=["More detailed, specific answers" if avg < 25 else
                           ("Broader cuisine exposure" if kitchen else "Fine-dining etiquette")],
        confidence="High" if overall >= 85 else "Medium",
        recommendation=f"Suitable for {c['role']} — based on structured interview responses.",
        mode="demo")

def ai_report(c, convo):
    kitchen = c["role"] in KITCHEN
    sys = ("You are MannaCrew AI's assessment engine. From the interview transcript, produce a "
      "Verified Interview Report as ONLY a JSON object — no markdown, no backticks. Schema: "
      '{"overall":0-100,"communication":0-100,"experience_match":0-100,"leadership":0-100,'
      f'"domain_label":"{"Food Safety & Hygiene" if kitchen else "Service Standards"}",'
      '"domain_value":0-100,"strengths":[3-4 short phrases],"needs_improvement":[1-2 short phrases],'
      '"confidence":"High"|"Medium"|"Low",'
      f'"recommendation":"one sentence on suitability for {c["role"]}"}}. '
      "Be evidence-based: vague answers lower scores, specific experienced answers raise them.")
    transcript = "\n".join(f"{'CANDIDATE' if m['role']=='user' else 'INTERVIEWER'}: {m['content']}" for m in convo)
    raw = call_claude([{"role":"user","content":"Interview transcript:\n"+transcript+"\n\nReturn the JSON report now."}], sys)
    return json.loads(re.sub(r"```json|```","",raw).strip())

# ─────────────────────────── routes ───────────────────────────
@app.post("/api/register")
def register(r: Register):
    cid = "c-" + uuid.uuid4().hex[:10]
    with closing(db()) as con, con:
        con.execute("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?,?,?,?)",
          (cid, r.name, r.phone, r.role, r.city, r.exp, r.org, r.summary,
           "registered", None, int(time.time()*1000)))
    return {"candidate_id": cid}

@app.post("/api/candidates/{cid}/summary")
def set_summary(cid: str, body: dict):
    with closing(db()) as con, con:
        con.execute("UPDATE candidates SET summary=? WHERE id=?", (body.get("summary",""), cid))
    return {"ok": True}

@app.post("/api/interview/start")
def start(body: dict):
    cid = body.get("candidate_id")
    with closing(db()) as con:
        c = con.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not c: raise HTTPException(404, "candidate not found")
    c = dict(c)
    iid = "i-" + uuid.uuid4().hex[:10]
    mode, convo, first_q = "demo", [], None
    if ANTHROPIC_KEY:
        try:
            convo = [{"role":"user","content":"Hello, I'm ready to begin."}]
            reply = call_claude(convo, sys_prompt(c))
            convo.append({"role":"assistant","content":reply})
            mode, first_q = "live", reply
        except Exception:
            mode, convo = "demo", []
    if mode == "demo":
        qs = demo_questions(c)
        first_q = (f"Hello {c['name'].split()[0]}, I'm your MannaCrew AI interviewer. I'll ask you "
                   f"5 questions about your work as a {c['role']}. Let's begin.\n\n{qs[0]}")
    with closing(db()) as con, con:
        con.execute("INSERT INTO interviews VALUES(?,?,?,?,?,0)",
                    (iid, cid, json.dumps(convo), 0, mode))
    return {"interview_id": iid, "question": first_q, "mode": mode, "question_no": 1}

@app.post("/api/interview/answer")
def answer(a: Answer):
    with closing(db()) as con:
        iv = con.execute("SELECT * FROM interviews WHERE id=?", (a.interview_id,)).fetchone()
        if not iv: raise HTTPException(404, "interview not found")
        c = dict(con.execute("SELECT * FROM candidates WHERE id=?", (iv["cand_id"],)).fetchone())
    convo = json.loads(iv["convo"]); n = iv["answers"] + 1
    convo.append({"role":"user","content":a.text})
    done, reply, report = False, None, None
    if iv["mode"] == "live":
        try:
            reply = call_claude(convo, sys_prompt(c))
            convo.append({"role":"assistant","content":reply})
            if reply.startswith("INTERVIEW_COMPLETE"):
                done = True
                reply = reply.replace("INTERVIEW_COMPLETE — ", "")
                try: report = ai_report(c, convo)
                except Exception:
                    ans = [m["content"] for m in convo if m["role"]=="user"][1:]
                    report = demo_report(c, ans)
        except Exception:
            # live failed mid-way -> continue in demo from question n+1
            with closing(db()) as con, con:
                con.execute("UPDATE interviews SET mode='demo' WHERE id=?", (a.interview_id,))
            iv = dict(iv); iv["mode"] = "demo"
    if iv["mode"] == "demo":
        qs = demo_questions(c)
        if n < 5:
            reply = ["Thank you.","Understood, thanks.","Got it.","That's helpful."][n%4] + "\n\n" + qs[n]
        else:
            done = True
            reply = f"Thank you, {c['name'].split()[0]}. Your interview is done and your report is being prepared."
            ans = [m["content"] for m in convo if m["role"]=="user"]
            if ans and ans[0].startswith("Hello, I'm ready"): ans = ans[1:]
            report = demo_report(c, ans)
    with closing(db()) as con, con:
        con.execute("UPDATE interviews SET convo=?, answers=?, done=? WHERE id=?",
                    (json.dumps(convo), n, int(done), a.interview_id))
        if done and report:
            con.execute("UPDATE candidates SET report=?, status='verified', ts=? WHERE id=?",
                        (json.dumps(report), int(time.time()*1000), iv["cand_id"]))
    out = {"reply": reply, "done": done, "question_no": min(n+1,5)}
    if report: out["report"] = report
    return out

@app.get("/api/profiles")
def profiles(role: str = "", city: str = "", min_score: int = 0, q: str = ""):
    with closing(db()) as con:
        rows = con.execute("SELECT * FROM candidates WHERE status='verified' ORDER BY ts DESC").fetchall()
    out = []
    for r in rows:
        rep = json.loads(r["report"])
        if role and r["role"] != role: continue
        if city and r["city"] != city: continue
        if rep["overall"] < min_score: continue
        hay = f'{r["name"]} {r["role"]} {r["org"]} {" ".join(rep["strengths"])}'.lower()
        if q and q.lower() not in hay: continue
        out.append(dict(id=r["id"], name=r["name"], role=r["role"], city=r["city"],
                        exp=r["exp"], org=r["org"], ts=r["ts"], report=rep))
    return out

@app.get("/api/profiles/{cid}")
def profile(cid: str):
    with closing(db()) as con:
        r = con.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
    if not r or not r["report"]: raise HTTPException(404, "not found")
    return dict(id=r["id"], name=r["name"], role=r["role"], city=r["city"],
                exp=r["exp"], org=r["org"], ts=r["ts"], report=json.loads(r["report"]))

@app.post("/api/hire")
def hire(h: Hire):
    with closing(db()) as con:
        c = con.execute("SELECT name, role FROM candidates WHERE id=?", (h.cand_id,)).fetchone()
        if not c: raise HTTPException(404, "candidate not found")
    hid = "h-" + uuid.uuid4().hex[:10]
    with closing(db()) as con, con:
        con.execute("INSERT INTO hires VALUES(?,?,?,?,?,?,?,?,?,?)",
          (hid, h.cand_id, c["name"], h.position or c["role"], h.org, h.contact,
           h.start, h.msg, "Sent", int(time.time()*1000)))
    return {"request_id": hid, "status": "Sent"}

@app.get("/api/requests")
def reqs():
    with closing(db()) as con:
        rows = con.execute("SELECT * FROM hires ORDER BY ts DESC").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/health")
def health():
    return {"ok": True, "ai": "live" if bool(ANTHROPIC_KEY) else "demo"}

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def index():
    return FileResponse("static/index.html")

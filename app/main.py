"""Authenticated job pipeline; remote sends deliberately cannot retry automatically."""
import base64, hashlib, hmac, html, io, json, logging, os, re, secrets, sqlite3, time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, urlsplit, urlunsplit, parse_qsl, urlencode
import httpx
from fastapi import FastAPI, Depends, Header, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("jobagent")
BASE = Path(__file__).resolve().parents[1]
TOKEN = os.getenv("APP_TOKEN", "")
DATABASE_URL = os.getenv("DATABASE_URL", "")
DB_PATH = os.getenv("SQLITE_PATH", str(BASE / "jobs.db"))
app = FastAPI(title="CareerFlow — Job Application Agent", version="1.0.0")

def now(): return datetime.now(timezone.utc).isoformat()
def require_token(x_app_token: str = Header(default="")):
    if not TOKEN or not hmac.compare_digest(x_app_token, TOKEN):
        raise HTTPException(401, "Invalid API token")
def digest(obj): return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

@contextmanager
def db():
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    else:
        conn = sqlite3.connect(DB_PATH, timeout=15)
        conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def run(conn, sql, args=()):
    return conn.execute(sql.replace("?", "%s") if DATABASE_URL else sql, args)

@app.on_event("startup")
def init():
    with db() as c:
        run(c, """CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY, source TEXT NOT NULL, external_id TEXT NOT NULL,
          title TEXT NOT NULL, company TEXT NOT NULL, description TEXT NOT NULL, url TEXT NOT NULL,
          recipient TEXT, score REAL NOT NULL, matched TEXT NOT NULL, candidate TEXT NOT NULL,
          letter TEXT NOT NULL, state TEXT NOT NULL, review_hash TEXT NOT NULL,
          created TEXT NOT NULL, sent TEXT, gmail_id TEXT, followup_done TEXT,
          UNIQUE(source,external_id))""")
        run(c, "CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, job_id TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL)")
        run(c, "CREATE TABLE IF NOT EXISTS controls (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

def event(c, job, action):
    run(c, "INSERT INTO events VALUES (?,?,?,?)", (secrets.token_hex(16), job, action, now()))
    log.info("pipeline action=%s job=%s", action, job[:12])

def get_job(c, uid):
    row = run(c, "SELECT * FROM jobs WHERE id=?", (uid,)).fetchone()
    if not row: raise HTTPException(404, "Job not found")
    return dict(row)

def candidate():
    return json.loads(Path(os.getenv("CANDIDATE_FILE", str(BASE/"data/candidate.json"))).read_text())

class JobIn(BaseModel):
    source: str = Field(min_length=1,max_length=64)
    external_id: str = Field(min_length=1,max_length=200)
    title: str = Field(min_length=1,max_length=300)
    company: str = Field(min_length=1,max_length=300)
    description: str = Field(min_length=1,max_length=20000)
    url: str = Field(max_length=1000)
    recipient: Optional[str] = Field(default=None,max_length=254)

def match(job, profile):
    hay = job["title"] + " " + job["description"]
    skills = profile["skills"]
    hits = [s for s in skills if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)",hay,re.I)]
    lex = len(hits)/max(len(skills),1)
    if os.getenv("MATCH_MODE","lexical")=="ollama":
        r = retry_get_post("POST",os.getenv("OLLAMA_URL","http://host.docker.internal:11434")+"/api/embed",
          json={"model":os.getenv("OLLAMA_EMBED_MODEL","nomic-embed-text"),"input":[hay, json.dumps(profile,ensure_ascii=False)]})
        a,b = r.json()["embeddings"]
        den = (sum(x*x for x in a)*sum(y*y for y in b))**0.5
        cos = max(0,min(1,sum(x*y for x,y in zip(a,b))/den)) if den else 0
        return round(100*(.6*cos+.4*lex),1),hits
    return round(100*lex,1),hits

def retry_get_post(method,url,**kwargs):
    for attempt in range(3):
        try:
            r=httpx.request(method,url,timeout=20,**kwargs)
            if r.status_code not in (429,500,502,503,504): r.raise_for_status(); return r
            if attempt==2: r.raise_for_status()
        except (httpx.ConnectError,httpx.ReadTimeout):
            if attempt==2: raise
        time.sleep(2**attempt)
    raise RuntimeError("unreachable")

def letter(job,p,hits):
    skills = ", ".join(hits) if hits else "the experience outlined in my CV"
    # Preserve only candidate-provided facts; no fabricated years or credentials.
    return (f"Dear {job['company']} recruitment team,\n\n"
            f"I would like to apply for the {job['title']} position. My background as {p['headline']} "
            f"includes {skills}. I am interested in discussing how my experience could support your team.\n\n"
            f"Please find my CV attached. Thank you for considering my application.\n\nKind regards,\n{p['name']}")

def insert(job):
    p=candidate(); score,hits=match(job,p); text=letter(job,p,hits)
    url=urlsplit(job["url"])
    if url.scheme not in ("http","https") or not url.netloc:
        raise HTTPException(422,"Absolute HTTP(S) job URL required")
    # Keep meaningful query parameters; remove common tracking parameters.
    query=urlencode(sorted((k,v) for k,v in parse_qsl(url.query,keep_blank_values=True) if not k.startswith("utm_") and k not in ("gclid","fbclid")))
    normalized=urlunsplit((url.scheme.lower(),url.netloc.lower(),url.path.rstrip("/"),query,""))
    uid=digest(normalized)[:32]
    review=digest([job,p,text,hits])
    with db() as c:
        cur=run(c, """INSERT INTO jobs (id,source,external_id,title,company,description,url,recipient,score,matched,candidate,letter,state,review_hash,created)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
          (uid,job["source"],job["external_id"],job["title"],job["company"],job["description"],job["url"],job["recipient"],
           score,json.dumps(hits),json.dumps(p,ensure_ascii=False),text,"review",review,now()))
        if cur.rowcount: event(c,uid,"prepared")
        return {"id":uid,"inserted":bool(cur.rowcount)}

@app.get("/health")
def health():
    with db() as c: run(c,"SELECT 1")
    return {"status":"ok"}

@app.post("/jobs", dependencies=[Depends(require_token)])
def ingest(job: JobIn): return insert(job.model_dump())

@app.post("/discover", dependencies=[Depends(require_token)])
def discover():
    source=os.getenv("JOB_SOURCE","demo")
    if source=="demo":
        items=json.loads((BASE/"data/jobs.json").read_text())
    elif source=="remotive":
        # Claim the 6-hour interval transactionally BEFORE network call.
        # Fail closed on concurrent runs and provider outage; no automatic email applications.
        cutoff=(datetime.now(timezone.utc)-timedelta(hours=6)).isoformat()
        with db() as c:
            changed=run(c,"INSERT INTO controls VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value WHERE controls.value < ?",("remotive_fetch",now(),cutoff))
            if not changed.rowcount: return {"skipped":"provider cooldown"}
        try:
            result=retry_get_post("GET","https://remotive.com/api/remote-jobs").json()
            items=[{"source":"remotive","external_id":str(j["id"]),"title":j["title"][:300],"company":j["company_name"][:300],"description":html.unescape(re.sub("<[^>]+>"," ",j["description"]))[:20000],"url":j["url"],"recipient":None} for j in result["jobs"][:100]]
        except Exception:
            log.exception("discovery error"); raise HTTPException(502,"Job provider unavailable")
    else: raise HTTPException(400,"Unknown job source")
    return {"source":source,"jobs":[insert(JobIn(**item).model_dump()) for item in items]}

@app.get("/jobs", dependencies=[Depends(require_token)])
def list_jobs():
    with db() as c:
        return [dict(row) for row in run(c,"SELECT id,title,company,url,score,state,source,created FROM jobs ORDER BY score DESC,created DESC").fetchall()]

@app.get("/jobs/{uid}", dependencies=[Depends(require_token)])
def job_detail(uid:str):
    with db() as c: return get_job(c,uid)

def pdf(job):
    p=json.loads(job["candidate"]); out=io.BytesIO(); can=canvas.Canvas(out,pagesize=A4)
    w,h=A4; y=h-48
    def line(s,bold=False,size=10):
        nonlocal y
        font="Helvetica-Bold" if bold else "Helvetica"
        for wrapped in simpleSplit(s,font,size,w-96):
            if y<50: can.showPage(); y=h-48
            can.setFont(font,size); can.drawString(48,y,wrapped); y-=size+5
    line(p["name"],True,20); line(p["headline"],True,13); line(p["email"])
    line("Skills",True,13); hits=json.loads(job["matched"])
    line(", ".join(hits+[s for s in p["skills"] if s not in hits]))
    line("Experience",True,13)
    for ex in p["experience"]:
        line(f'{ex["title"]} | {ex["company"]} | {ex["dates"]}',True)
        for b in ex["bullets"]: line("- "+b)
    line("Education",True,13)
    for e in p["education"]: line(e)
    can.save(); return out.getvalue()

@app.get("/jobs/{uid}/cv", dependencies=[Depends(require_token)])
def download(uid:str):
    with db() as c: job=get_job(c,uid)
    return Response(pdf(job), media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=CV.pdf"})

class Review(BaseModel):
    review_hash: str
    approve: bool
    recipient: Optional[str] = None

def valid_email(value):
    return value and re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",value) and not value.endswith(".invalid")

@app.post("/jobs/{uid}/review", dependencies=[Depends(require_token)])
def review(uid:str, body:Review):
    with db() as c:
        j=get_job(c,uid)
        if not hmac.compare_digest(j["review_hash"], body.review_hash): raise HTTPException(409,"Stale review")
        recipient=body.recipient or j["recipient"]
        if body.approve and j["source"]!="demo" and not valid_email(recipient): raise HTTPException(400,"Verified recipient required")
        state="approved" if body.approve else "rejected"
        if not run(c,"UPDATE jobs SET state=?,recipient=? WHERE id=? AND state='review'",(state,recipient,uid)).rowcount:
            raise HTTPException(409,"Already reviewed")
        event(c,uid,state); return {"state":state}

def gmail_send(j):
    credential=httpx.post("https://oauth2.googleapis.com/token",data={
      "grant_type":"refresh_token","client_id":os.environ["GMAIL_CLIENT_ID"],
      "client_secret":os.environ["GMAIL_CLIENT_SECRET"],"refresh_token":os.environ["GMAIL_REFRESH_TOKEN"]},timeout=20)
    credential.raise_for_status(); bearer=credential.json()["access_token"]
    msg=EmailMessage(); msg["To"]=j["recipient"]; msg["Subject"]="Application: "+j["title"].replace("\n"," ").replace("\r"," ")
    msg["Message-ID"]=f'<{j["id"]}@careerflow.local>'; msg.set_content(j["letter"])
    msg.add_attachment(pdf(j),maintype="application",subtype="pdf",filename="CV.pdf")
    r=httpx.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send",headers={"Authorization":"Bearer "+bearer},
      json={"raw":base64.urlsafe_b64encode(msg.as_bytes()).decode()},timeout=30)
    r.raise_for_status();return r.json()["id"]

@app.post("/jobs/{uid}/send", dependencies=[Depends(require_token)])
def send(uid:str):
    if os.getenv("GMAIL_ENABLED","false")!="true": raise HTTPException(403,"Sending disabled")
    with db() as c:
        j=get_job(c,uid)
        if j["source"]=="demo" or not valid_email(j["recipient"]): raise HTTPException(403,"Demo/unverified recipient cannot send")
        if not run(c,"UPDATE jobs SET state='sending' WHERE id=? AND state='approved'",(uid,)).rowcount: raise HTTPException(409,"Approval required or already attempted")
        event(c,uid,"sending")
    try:
        mid=gmail_send(j)
    except Exception:
        # A timeout may mean already sent. Do not retry; operator checks Gmail Sent.
        with db() as c:
            run(c,"UPDATE jobs SET state='unknown' WHERE id=? AND state='sending'",(uid,));event(c,uid,"delivery_unknown")
        raise HTTPException(502,"Delivery uncertain; verify Gmail Sent manually")
    with db() as c:
        run(c,"UPDATE jobs SET state='sent', sent=?, gmail_id=? WHERE id=? AND state='sending'",(now(),mid,uid))
        event(c,uid,"sent")
    return {"state":"sent","gmail_id":mid}

@app.get("/followups", dependencies=[Depends(require_token)])
def followups():
    cutoff=(datetime.now(timezone.utc)-timedelta(days=7)).isoformat()
    with db() as c: return [dict(r) for r in run(c,"SELECT id,title,company,sent FROM jobs WHERE state='sent' AND sent<=? AND followup_done IS NULL",(cutoff,)).fetchall()]

class Outcome(BaseModel):
    state: str

@app.post("/jobs/{uid}/outcome", dependencies=[Depends(require_token)])
def outcome(uid:str, body:Outcome):
    if body.state not in ("responded","interview","rejected_by_employer","closed"):
        raise HTTPException(400,"Unsupported outcome")
    with db() as c:
        if not run(c,"UPDATE jobs SET state=? WHERE id=? AND state IN ('sent','responded','interview')",(body.state,uid)).rowcount:
            raise HTTPException(409,"Cannot update outcome")
        event(c,uid,body.state)
    return {"state":body.state}

@app.post("/jobs/{uid}/followup-done", dependencies=[Depends(require_token)])
def followup_done(uid:str):
    with db() as c:
        if not run(c,"UPDATE jobs SET followup_done=? WHERE id=? AND state='sent' AND followup_done IS NULL",(now(),uid)).rowcount:
            raise HTTPException(409,"No open followup")
        event(c,uid,"followup_done")
    return {"state":"done"}

@app.get("/metrics", dependencies=[Depends(require_token)])
def metrics():
    with db() as c: return {"states":{r["state"]:r["n"] for r in run(c,"SELECT state, COUNT(*) AS n FROM jobs GROUP BY state").fetchall()}, "events":run(c,"SELECT COUNT(*) AS n FROM events").fetchone()["n"]}

@app.get("/", response_class=HTMLResponse)
def dashboard(): return (BASE/"app/dashboard.html").read_text()

import os, json, time, base64, hashlib, secrets, datetime as dt
from pathlib import Path
import anthropic
from fastapi import FastAPI, Depends, Header, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text

database_url = os.getenv("DATABASE_URL")
if os.getenv("VERCEL") and not database_url:
    raise RuntimeError("Set DATABASE_URL to a persistent PostgreSQL database before deploying to Vercel.")
url = database_url or "sqlite:///docpet.db"
for p in ("postgres://", "postgresql://"):
    if url.startswith(p): url = "postgresql+psycopg://" + url[len(p):]
db = create_engine(url, pool_pre_ping=True)
with db.begin() as c:
    for q in ("users(email TEXT PRIMARY KEY, salt TEXT, hash TEXT, herd TEXT)",
              "sessions(token TEXT PRIMARY KEY, email TEXT, expires BIGINT)",
              "usage(email TEXT, day TEXT, n INTEGER, PRIMARY KEY(email, day))"):
        c.execute(text("CREATE TABLE IF NOT EXISTS " + q))
app = FastAPI(title="DocPet")
fails = {}

class Login(BaseModel):
    email: str
    password: str

def digest(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def session(c, email):
    token = secrets.token_urlsafe(32)
    c.execute(text("INSERT INTO sessions VALUES(:t,:e,:x)"), {"t": token, "e": email, "x": int(time.time()) + 7*86400})
    return {"token": token}

@app.post("/api/register")
def register(b: Login):
    email = b.email.strip().lower()
    if "@" not in email or len(email) > 200: raise HTTPException(400, "Enter a valid email address.")
    if not 8 <= len(b.password) <= 128: raise HTTPException(400, "Use a password of 8 to 128 characters.")
    salt = secrets.token_hex(16)
    with db.begin() as c:
        r = c.execute(text("INSERT INTO users VALUES(:e,:s,:h,'[]') ON CONFLICT DO NOTHING"),
                      {"e": email, "s": salt, "h": digest(b.password, salt)})
        if not r.rowcount: raise HTTPException(409, "This email already has an account.")
        return session(c, email)

@app.post("/api/login")
def login(b: Login):
    email = b.email.strip().lower()
    recent = [t for t in fails.get(email, []) if t > time.time() - 900]
    if len(recent) >= 5: raise HTTPException(429, "Too many tries. Wait 15 minutes.")
    with db.begin() as c:
        u = c.execute(text("SELECT salt, hash FROM users WHERE email=:e"), {"e": email}).first()
        if not u or len(b.password) > 128 or not secrets.compare_digest(u.hash, digest(b.password, u.salt)):
            fails[email] = recent + [time.time()]
            raise HTTPException(401, "Wrong email or password.")
        fails.pop(email, None)
        return session(c, email)

def user(authorization: str = Header("")):
    with db.connect() as c:
        r = c.execute(text("SELECT email FROM sessions WHERE token=:t AND expires>:now"),
                      {"t": authorization.removeprefix("Bearer "), "now": int(time.time())}).first()
    if not r: raise HTTPException(401, "Please log in again.")
    return r.email

@app.get("/api/herd")
def get_herd(email: str = Depends(user)):
    with db.connect() as c:
        return json.loads(c.execute(text("SELECT herd FROM users WHERE email=:e"), {"e": email}).scalar())

@app.put("/api/herd")
def put_herd(herd: list[dict], email: str = Depends(user)):
    data = json.dumps(herd)
    if len(data) > 500_000: raise HTTPException(413, "Too many records.")
    with db.begin() as c:
        c.execute(text("UPDATE users SET herd=:h WHERE email=:e"), {"h": data, "e": email})
    return {"ok": True}

@app.post("/api/assess")
def assess(file: UploadFile = File(...), species: str = Form(...), notes: str = Form(""), email: str = Depends(user)):
    raw = file.file.read(4_000_001)
    if len(raw) > 4_000_000 or file.content_type != "image/jpeg": raise HTTPException(400, "Send a JPEG under 4 MB.")
    if species not in ("Cattle", "Goat", "Donkey"): raise HTTPException(400, "Unknown species.")
    if not os.getenv("ANTHROPIC_API_KEY"): raise HTTPException(503, "Photo assessment isn't set up.")
    with db.begin() as c:
        n = c.execute(text("INSERT INTO usage VALUES(:e,:d,1) ON CONFLICT(email,day) DO UPDATE SET n=usage.n+1 RETURNING n"),
                      {"e": email, "d": str(dt.date.today())}).scalar()
    if n > int(os.getenv("DAILY_PHOTOS", "10")): raise HTTPException(429, "Daily photo limit reached.")
    prompt = (f"Species stated: {species}. Farmer notes: {notes[:1000] or 'none'}. Give: visible abnormalities "
              "(or say none, unclear photo, or wrong animal); possible causes, most likely first, with visual evidence "
              "and uncertainty; what a photo cannot show; what to check; next steps and whether a vet is urgent.")
    try:
        r = anthropic.Anthropic().messages.create(
            model=os.getenv("MODEL", "claude-sonnet-5-5"), max_tokens=3000,
            system="You assist livestock farmers in Uganda. Plain simple English, no markdown. Never state a confirmed diagnosis or a drug dose.",
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(raw).decode()}},
                {"type": "text", "text": prompt}]}])
    except anthropic.APIError:
        raise HTTPException(502, "Photo assessment failed. Try again.")
    return {"text": "".join(b.text for b in r.content if b.type == "text")}

@app.get("/")
def home():
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")

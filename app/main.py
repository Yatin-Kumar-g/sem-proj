import datetime as dt
import hashlib
import hmac
import io
import os
import re
import secrets
import threading
import time
import zipfile
from collections import Counter
from contextlib import asynccontextmanager, contextmanager
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from . import demo, report
from .scanner import ROOT, compare, scan
from .sources import check_files, from_github, from_zip
from .storage import Base, Decision, Login, Project, Scan, User, engine, session

STATIC = ROOT / "app/static"
gate = threading.BoundedSemaphore(2)


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="NeuralForge", version="1.0.0", lifespan=lifespan)


class RequestLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)
        request = Request(scope)
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return await JSONResponse({"detail": "Cross-origin write rejected."}, 403)(
                scope, receive, send
            )
        body = bytearray()
        while True:
            chunk = await receive()
            if chunk["type"] == "http.disconnect":
                return
            body.extend(chunk.get("body", b""))
            if len(body) > 3_000_000:
                return await JSONResponse({"detail": "Request exceeds 3 MB."}, 413)(
                    scope, receive, send
                )
            if not chunk.get("more_body"):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            value, body = bytes(body), None
            return {"type": "http.request", "body": value, "more_body": False}

        return await self.app(scope, replay, send)


app.add_middleware(RequestLimits)


@app.middleware("http")
async def headers(req, call_next):
    response = await call_next(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if req.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
    return response


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=256)
    name: str = Field(default="", max_length=80)


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Source(BaseModel):
    files: dict[str, str] | None = None
    archive: str | None = None
    repository: str | None = None
    branch: str = "main"
    parent: int | None = None

    @model_validator(mode="after")
    def one_input(self):
        if sum(x is not None for x in (self.files, self.archive, self.repository)) != 1:
            raise ValueError("Choose one source input.")
        return self


class Review(BaseModel):
    action: Literal["apply", "dismiss", "reopen"]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def pwd(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2
    ).hex()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db, user, response):
    token = secrets.token_urlsafe(32)
    ttl = 7 * 86400
    db.execute(delete(Login).where(Login.expires <= int(time.time())))
    db.add(
        Login(token=token_hash(token), user_id=user.id, expires=int(time.time()) + ttl)
    )
    response.set_cookie(
        "nf_session",
        token,
        max_age=ttl,
        httponly=True,
        samesite="strict",
        secure=os.getenv("NF_HTTPS") == "1",
    )
    return {"name": user.name, "email": user.email}


def current(nf_session: str = Cookie(default="")):
    with session() as db:
        record = db.get(Login, token_hash(nf_session))
        if not record or record.expires <= time.time():
            raise HTTPException(401, "Sign in to open your workspace.")
        return record.user_id


@app.post("/api/register", status_code=201)
def register(data: Credentials, response: Response):
    name, email = data.name.strip(), data.email.strip().lower()
    if not name or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter your name and a valid email address.")
    salt = secrets.token_bytes(16)
    user = User(
        name=name, email=email, password=salt.hex() + "$" + pwd(data.password, salt)
    )
    try:
        with session() as db:
            db.add(user)
            db.flush()
            return issue(db, user, response)
    except IntegrityError:
        raise HTTPException(409, "This email already has an account.")


@app.post("/api/login")
def login(data: Credentials, response: Response):
    with session() as db:
        user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
        stored = (
            user.password
            if user and "$" in user.password
            else "00" * 16 + "$" + "00" * 64
        )
        salt, digest = stored.split("$")
        if (
            not hmac.compare_digest(pwd(data.password, bytes.fromhex(salt)), digest)
            or not user
        ):
            raise HTTPException(401, "Email or password is incorrect.")
        return issue(db, user, response)


@app.post("/api/logout")
def logout(response: Response, nf_session: str = Cookie(default="")):
    with session() as db:
        db.execute(delete(Login).where(Login.token == token_hash(nf_session)))
    response.delete_cookie("nf_session")
    return {"ok": True}


@app.get("/api/me")
def me(uid: int = Depends(current)):
    with session() as db:
        user = db.get(User, uid)
        return {"name": user.name, "email": user.email}


def project_for(db, pid, uid):
    p = db.get(Project, pid)
    if not p or p.owner != uid:
        raise HTTPException(404, "Project unavailable.")
    return p


def scan_for(db, pid, sid):
    s = db.get(Scan, sid)
    if not s or s.project != pid:
        raise HTTPException(404, "Scan unavailable.")
    return s


@contextmanager
def slot():
    if not gate.acquire(blocking=False):
        raise HTTPException(429, "Both analysis slots are busy. Try again shortly.")
    try:
        yield
    finally:
        gate.release()


def save_scan(db, pid, files, result, label, parent=None, from_finding=None):
    if parent:
        result["delta"] = compare(parent.result["findings"], result["findings"])
    summary = {
        "counts": dict(Counter(f["severity"] for f in result["findings"])),
        "total": len(result["findings"]),
        "files": len(files),
        "warnings": len(result["warnings"]),
        "delta": result.get("delta"),
    }
    s = Scan(
        project=pid,
        from_finding=from_finding,
        parent=parent.id if parent else None,
        created=now(),
        label=label,
        files=files,
        result=result,
        summary=summary,
    )
    db.add(s)
    db.flush()
    return s.id


@app.post("/api/demo", status_code=201)
def start_demo(response: Response):
    with slot():
        result = scan(demo.FILES)
    with session() as db:
        user = User(
            name="Demo reviewer",
            email=secrets.token_hex(12) + "@demo.invalid",
            password="guest",
        )
        db.add(user)
        db.flush()
        p = Project(name="Catalog service", owner=user.id, created=now())
        db.add(p)
        db.flush()
        sid = save_scan(db, p.id, demo.FILES, result, "Demo baseline")
        return {"user": issue(db, user, response), "project": p.id, "scan": sid}


@app.get("/api/projects")
def projects(uid: int = Depends(current)):
    with session() as db:
        return [
            {"id": p.id, "name": p.name, "created": p.created}
            for p in db.scalars(
                select(Project).where(Project.owner == uid).order_by(Project.id.desc())
            )
        ]


@app.post("/api/projects", status_code=201)
def create_project(data: Name, uid: int = Depends(current)):
    if not data.name.strip():
        raise HTTPException(422, "Enter a project name.")
    with session() as db:
        p = Project(name=data.name.strip(), owner=uid, created=now())
        db.add(p)
        db.flush()
        return {"id": p.id, "name": p.name}


@app.get("/api/projects/{pid}/scans")
def history(pid: int, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        rows = db.execute(
            select(Scan.id, Scan.created, Scan.label, Scan.parent, Scan.summary)
            .where(Scan.project == pid)
            .order_by(Scan.id.desc())
        )
        return [dict(r._mapping) for r in rows]


@app.post("/api/projects/{pid}/scans", status_code=201)
def new_scan(pid: int, data: Source, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        prior = (
            data.parent
            if data.parent is not None
            else db.scalar(
                select(Scan.id)
                .where(Scan.project == pid)
                .order_by(Scan.id.desc())
                .limit(1)
            )
        )
        if prior is not None:
            scan_for(db, pid, prior)
    with slot():
        skipped = 0
        if data.files is not None:
            files, label = check_files(data.files), "Source upload"
        elif data.archive is not None:
            (files, skipped), label = from_zip(data.archive), "ZIP upload"
        else:
            (files, skipped), label = (
                from_github(data.repository, data.branch),
                "GitHub import",
            )
        result = scan(files)
        if skipped:
            result["warnings"].append(
                f"{skipped} unsupported or excluded archive entries skipped."
            )
    with session() as db:
        parent = scan_for(db, pid, prior) if prior is not None else None
        return {"id": save_scan(db, pid, files, result, label, parent)}


def decisions_for(db, sid):
    return dict(
        db.execute(
            select(Decision.finding, Decision.status).where(Decision.scan == sid)
        ).all()
    )


@app.get("/api/projects/{pid}/scans/{sid}")
def detail(pid: int, sid: int, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        s = scan_for(db, pid, sid)
        return {
            "id": s.id,
            "created": s.created,
            "parent": s.parent,
            "label": s.label,
            "files": s.files,
            **s.result,
            "decisions": decisions_for(db, sid),
        }


@app.post("/api/projects/{pid}/scans/{sid}/findings/{fid}")
def review(pid: int, sid: int, fid: int, data: Review, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        s = scan_for(db, pid, sid)
        f = next((x for x in s.result["findings"] if x["id"] == fid), None)
        if not f:
            raise HTTPException(404, "Finding unavailable.")
        existing = db.scalar(
            select(Scan.id).where(Scan.parent == sid, Scan.from_finding == fid)
        )
        if existing is not None:
            if data.action == "apply":
                return {"id": existing}
            raise HTTPException(
                409, "This fix has already been applied to a child snapshot."
            )
        if data.action != "apply":
            db.merge(
                Decision(
                    scan=sid,
                    finding=fid,
                    status="dismissed" if data.action == "dismiss" else "open",
                )
            )
            return {"id": sid}
        if not f["patch"]:
            raise HTTPException(422, "This finding requires a manual edit.")
        files = dict(s.files)
        patch = f["patch"]
        if patch.get("line") is None:
            raise HTTPException(422, "Patch unavailable.")
        lines = files[f["path"]].splitlines(keepends=True)
        no, col = patch["line"] - 1, patch["column"]
        row = lines[no]
        if row[col : col + len(patch["old"])] != patch["old"]:
            raise HTTPException(409, "Source no longer matches the proposed change.")
        lines[no] = row[:col] + patch["new"] + row[col + len(patch["old"]) :]
        files[f["path"]] = "".join(lines)
    with slot():
        result = scan(files)
    try:
        with session() as db:
            parent = scan_for(db, pid, sid)
            new_id = save_scan(
                db,
                pid,
                files,
                result,
                f"Reviewed fix · {f['rule']}",
                parent,
                from_finding=fid,
            )
            db.merge(Decision(scan=sid, finding=fid, status="applied"))
            return {"id": new_id}
    except IntegrityError:
        with session() as db:
            existing = db.scalar(
                select(Scan.id).where(Scan.parent == sid, Scan.from_finding == fid)
            )
            if existing is None:
                raise
            return {"id": existing}


@app.get("/api/projects/{pid}/scans/{sid}/changes")
def changes(pid: int, sid: int, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        current_scan = scan_for(db, pid, sid)
        if not current_scan.parent:
            raise HTTPException(422, "A baseline has no parent snapshot.")
        parent = scan_for(db, pid, current_scan.parent)

        def unmatched(left, right):
            available = Counter(f["fingerprint"] for f in right)
            result = []
            for f in left:
                key = f["fingerprint"]
                if available[key]:
                    available[key] -= 1
                else:
                    result.append(
                        {k: f[k] for k in ("title", "rule", "path", "line", "severity")}
                    )
            return result

        old, new = parent.result["findings"], current_scan.result["findings"]
        return {
            "parent": parent.id,
            "added": unmatched(new, old),
            "cleared": unmatched(old, new),
        }


@app.get("/api/projects/{pid}/scans/{sid}/source.zip")
def export_source(pid: int, sid: int, uid: int = Depends(current)):
    with session() as db:
        project_for(db, pid, uid)
        files = scan_for(db, pid, sid).files
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, text in files.items():
            archive.writestr(path, text.encode("utf-8"))
    return Response(
        output.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="NeuralForge-source-{sid}.zip"'
        },
    )


@app.get("/api/projects/{pid}/scans/{sid}/report.pdf")
def pdf(pid: int, sid: int, uid: int = Depends(current)):
    with session() as db:
        p = project_for(db, pid, uid)
        s = scan_for(db, pid, sid)
        payload = report.generate(p, s, decisions_for(db, sid))
    return Response(
        payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="NeuralForge-scan-{sid}.pdf"'
        },
    )


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")

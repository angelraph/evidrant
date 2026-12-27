from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from . import intake, words
from .agents.rules import RuleTeam
from .dataset import Comparison, Period
from .engine import Engine, report
from .events import Store
from .practice import A, B, practice

EXAMPLES = {"practice", "taxi"}

log = logging.getLogger("evidrant")
ROOT = Path(__file__).resolve().parent.parent
TAXI = (Period(date(2024, 1, 1), date(2024, 1, 31)), Period(date(2025, 1, 1), date(2025, 1, 31)))


def example(name: str):
    if name == "taxi":
        return intake.load(ROOT / "data" / "taxi"), *TAXI
    return practice(), A, B


class Settings:
    def __init__(self, env=None):
        if env is None:
            load_dotenv(ROOT / ".env")       # Local use only. Real environment settings win.
            env = os.environ
        self.var = Path(env.get("EVIDRANT_VAR", ROOT / "var"))
        self.ai_on = env.get("EVIDRANT_AI", "auto") != "off" and bool(env.get("OPENAI_API_KEY"))
        self.run_usd = float(env.get("EVIDRANT_RUN_USD", "0.15"))
        self.day_usd = float(env.get("EVIDRANT_DAY_USD", "0.50"))
        self.total_usd = float(env.get("EVIDRANT_TOTAL_USD", "2"))
        self.code = env.get("EVIDRANT_AI_CODE", "")     # When set, only visitors holding the code can use paid AI.
        self.per_hour = int(env.get("EVIDRANT_RUNS_PER_HOUR", "10"))
        self.keep_hours = float(env.get("EVIDRANT_KEEP_HOURS", "24"))
        self.proxy = env.get("EVIDRANT_TRUST_PROXY") == "1"
        self.salt = env.get("EVIDRANT_SALT", uuid.uuid4().hex)


class Runner:
    def __init__(self, cfg: Settings, team=None):
        self.cfg, self.store = cfg, Store(cfg.var / "evidrant.db")
        self.pool = ThreadPoolExecutor(3)
        self.stop, self.lock = threading.Event(), threading.Lock()
        self.busy: dict[str, bool] = {}       # run -> is it using AI
        self.cache: dict[str, Comparison] = {}
        self._team = team

    def comparison(self, run: str) -> Comparison:
        c = self.cache.get(run)
        if c is None:
            k = self.store.config(run)
            ds = example(k["source"])[0] if k["source"] in EXAMPLES else intake.load(self.cfg.var / "data" / k["source"])
            c = Comparison(ds, *(Period(*map(date.fromisoformat, k[p])) for p in "ab"))
            while len(self.cache) >= 20:
                self.cache.pop(next(iter(self.cache)))
            self.cache[run] = c
        return c

    def ai_allowed(self) -> bool:
        """Reserve a full run's limit for every AI run in progress, so runs side by side cannot pass a cap."""
        held = sum(self.busy.values()) * self.cfg.run_usd
        need = held + self.cfg.run_usd
        return self.cfg.ai_on and self.store.spent_today() + need <= self.cfg.day_usd and self.store.spent_ever() + need <= self.cfg.total_usd

    def submit(self, run: str) -> None:
        with self.lock:
            if run in self.busy:
                return
            if len(self.busy) >= 30:
                raise HTTPException(503, "Evidrant is busy right now. Please try again in a minute.")
            self.busy[run] = self.store.config(run)["ai"] and self.ai_allowed()
        self.pool.submit(self._work, run)

    def _work(self, run: str) -> None:
        try:
            team = RuleTeam()
            if self.busy[run]:
                if self._team is None:
                    from .agents.model import ModelTeam
                    self._team = ModelTeam()
                team = self._team
            Engine(self.store, self.comparison(run), team, max_usd=self.cfg.run_usd).run(run, self.stop.is_set)
        except Exception:
            log.exception("run failed")
            if self.store.config(run):
                self.store.append(run, "broken", {})
        finally:
            with self.lock:
                self.busy.pop(run, None)

    def clean(self) -> None:
        old = time.time() - self.cfg.keep_hours * 3600
        for folder in ("uploads", "data"):
            for p in (self.cfg.var / folder).glob("*"):
                limit = time.time() - 3600 if folder == "uploads" else old
                if p.stat().st_mtime < limit:
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        for run in self.store.older_than(old):
            if run not in self.busy:
                self.store.delete_run(run)
                self.cache.pop(run, None)

    def forget(self, run: str) -> None:
        k = self.store.config(run)
        self.store.delete_run(run)
        self.cache.pop(run, None)
        if k and k["source"] not in EXAMPLES:
            shutil.rmtree(self.cfg.var / "data" / k["source"], ignore_errors=True)


class Columns(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: str
    date_format: str
    amount: str
    count: str | None = None
    fee: str | None = None
    groups: list[str] = Field(default_factory=list, max_length=3)
    factors: list[str] = Field(default_factory=list, max_length=5)


class NewRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    a: tuple[date, date] | None = None
    b: tuple[date, date] | None = None
    ai: bool = True


def _id(x: str) -> str:
    try:
        return uuid.UUID(x).hex
    except ValueError:
        raise HTTPException(404, "We could not find that.") from None


def create_app(cfg: Settings | None = None, team=None) -> FastAPI:
    cfg = cfg or Settings()
    r = Runner(cfg, team)
    for f in ("uploads", "data"):
        (cfg.var / f).mkdir(parents=True, exist_ok=True)

    @asynccontextmanager
    async def life(_):
        r.clean()
        for run in r.store.unfinished():
            r.submit(run)

        def sweep():
            while not r.stop.wait(900):
                try:
                    r.clean()
                except Exception:
                    log.exception("cleaning failed")
        threading.Thread(target=sweep, daemon=True).start()
        yield
        r.stop.set()                 # Runs pause after their current step and resume on the next start.
        r.pool.shutdown(wait=True, cancel_futures=True)

    app = FastAPI(title="Evidrant", lifespan=life, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.runner = r

    @app.middleware("http")
    async def guard(req: Request, call_next):
        size = req.headers.get("content-length")
        if req.method == "POST" and (size is None or not size.isdigit() or int(size) > intake.MAX_BYTES + 10_000):
            return JSONResponse({"detail": f"Files can be up to {intake.MAX_BYTES // 1024 // 1024} MB."}, 413)
        res = await call_next(req)
        res.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"})
        if not req.url.path.startswith("/api/docs"):
            res.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
        if req.url.path.startswith("/api"):
            res.headers["Cache-Control"] = "no-store"
        return res

    @app.exception_handler(intake.FileProblem)
    async def bad_file(_, e):
        return JSONResponse({"detail": str(e)}, 422)

    def limit(req: Request, kind: str, n: int) -> None:
        ip = (req.headers.get("cf-connecting-ip") if cfg.proxy else None) or (req.client.host if req.client else "")
        if not r.store.allow_visit(kind + hashlib.sha256((cfg.salt + ip).encode()).hexdigest(), n):
            raise HTTPException(429, "You have reached the hourly limit. Please try again later, or open the saved example.")

    def may_use_ai(req: Request) -> bool:
        return not cfg.code or hmac.compare_digest(req.headers.get("x-ai-code", "").encode(), cfg.code.encode())

    @app.get("/api/status")
    def status(req: Request):
        return {"ok": True, "ai": may_use_ai(req) and r.ai_allowed(), "ai_configured": cfg.ai_on, "ai_needs_link": not may_use_ai(req), "keep_hours": cfg.keep_hours,
                "max_mb": intake.MAX_BYTES // 1024 // 1024, "example": {"a": [str(A.start), str(A.end)], "b": [str(B.start), str(B.end)]}}

    @app.post("/api/uploads")
    def upload(req: Request, file: UploadFile = File()):
        limit(req, "up", 30)
        uid = uuid.uuid4().hex
        path = cfg.var / "uploads" / f"{uid}.csv"
        try:
            with open(path, "wb") as out:
                n = 0
                while chunk := file.file.read(1 << 20):
                    n += len(chunk)
                    if n > intake.MAX_BYTES:
                        raise HTTPException(413, "This file is too large.")
                    out.write(chunk)
            return {"id": uid, "name": (file.filename or "Your data")[:80], **intake.inspect(path)}
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    @app.post("/api/uploads/{uid}/columns")
    def columns(uid: str, c: Columns):
        path = cfg.var / "uploads" / f"{_id(uid)}.csv"
        if not path.exists():
            raise HTTPException(404, "This upload has expired. Please add the file again.")
        ds, info = intake.build(path, date_col=c.date, date_format=c.date_format, amount=c.amount, count=c.count, fee=c.fee, groups=c.groups, factors=c.factors)
        did = uuid.uuid4().hex
        intake.save(ds, cfg.var / "data" / did)
        return {"source": did, **info, "periods": intake.suggest_periods(ds), "days": int(ds.rows["date"].nunique())}

    @app.delete("/api/uploads/{uid}")
    def drop(uid: str):
        (cfg.var / "uploads" / f"{_id(uid)}.csv").unlink(missing_ok=True)
        return {"ok": True}

    @app.post("/api/runs", status_code=201)
    def start(req: Request, n: NewRun):
        if n.source in EXAMPLES:
            ds, a, b = example(n.source)
        else:
            folder = cfg.var / "data" / _id(n.source)
            if not folder.exists():
                raise HTTPException(404, "This data has expired. Please add the file again.")
            if not n.a or not n.b:
                raise HTTPException(422, "Choose both periods.")
            ds = intake.load(folder)
        try:
            if n.source not in EXAMPLES:
                a, b = Period(*n.a), Period(*n.b)
            if max(len(a.days), len(b.days)) > 400:
                raise ValueError("Each period can be up to 400 days long.")
            c = Comparison(ds, a, b)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        limit(req, "run", cfg.per_hour)
        run = uuid.uuid4().hex
        r.store.create(run, {"source": n.source if n.source in EXAMPLES else _id(n.source), "name": ds.name, "note": ds.note, "ai": n.ai and may_use_ai(req),
                             "a": [str(a.start), str(a.end)], "b": [str(b.start), str(b.end)]})
        r.cache[run] = c
        try:
            r.submit(run)
        except HTTPException:
            r.store.delete_run(run)
            raise
        return {"id": run}

    def view(run: str, after: int, without: list[str]):
        k = r.store.config(run)
        if not k:
            raise HTTPException(404, "This investigation has expired or was deleted.")
        events = r.store.events(run)
        if any(e["type"] == "broken" for e in events):
            raise HTTPException(500, "Something went wrong with this investigation. Please start it again.")
        if not events:
            return k, [], None
        rep = report(r.comparison(run), events, frozenset(without))
        return k, [{**e, "text": words.sentence(e)} for e in events if e["seq"] > after], {**rep, "headline": words.headline(rep)}

    @app.get("/api/runs/{run}")
    def get(run: str, after: int = 0, without: list[str] = Query(default=[], max_length=6)):
        k, ev, rep = view(_id(run), after, without)
        return {"config": k, "events": ev, "report": rep}

    @app.get("/api/runs/{run}/report.md")
    def download(run: str, without: list[str] = Query(default=[], max_length=6)):
        k, _, rep = view(_id(run), 0, without)
        if not rep or not rep["stopped"]:
            raise HTTPException(409, "The investigation is still running.")
        return PlainTextResponse(words.markdown(rep, k), media_type="text/markdown",
                                 headers={"Content-Disposition": 'attachment; filename="evidrant-report.md"'})

    @app.delete("/api/runs/{run}")
    def forget(run: str):
        run = _id(run)
        if run in r.busy:
            raise HTTPException(409, "Please wait for the investigation to finish.")
        r.forget(run)
        return {"ok": True}

    saved = ROOT / "recordings"

    @app.get("/api/recordings")
    def recordings():
        return [{"id": p.stem, **{k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if k in ("title", "recorded_at", "by")}}
                for p in sorted(saved.glob("*.json"))]

    @app.get("/api/recordings/{name}")
    def recording(name: str):
        p = next((p for p in saved.glob("*.json") if p.stem == name), None)
        if p is None:
            raise HTTPException(404, "We could not find that recording.")
        return FileResponse(p, media_type="application/json")

    dist = ROOT / "web" / "dist"
    files = {p.relative_to(dist).as_posix(): p for p in dist.rglob("*") if p.is_file()} if dist.exists() else {}

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        if path in files:
            return FileResponse(files[path])
        if "index.html" in files:
            return FileResponse(files["index.html"], headers={"Cache-Control": "no-cache"})
        return PlainTextResponse("The web app has not been built. Run: npm --prefix web run build", 503)

    return app

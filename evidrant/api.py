"""The web API. It keeps no customer data: a file is read, answered and forgotten within one request."""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import logging
import os
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import blind, intake, sheet, words
from .agents.rules import RuleTeam
from .dataset import Comparison, Period
from .engine import Engine, fold, report, variants
from .events import Store
from .practice import A, B, practice
from .skeptic import blind_spots

EXAMPLES = ("practice", "taxi")
log = logging.getLogger("evidrant")
HERE = Path(__file__).resolve().parent.parent
ROOT = HERE if (HERE / "data" / "taxi").exists() else Path.cwd()
TAXI = (Period(date(2024, 1, 1), date(2024, 1, 31)), Period(date(2025, 1, 1), date(2025, 1, 31)))


@lru_cache(maxsize=2)
def example(name: str):
    if name == "taxi":
        return intake.load(ROOT / "data" / "taxi"), *TAXI
    return practice(), A, B


class Settings:
    def __init__(self, env=None):
        if env is None:
            load_dotenv(ROOT / ".env")       # Local use only. Real environment settings win.
            env = os.environ
        self.vercel = bool(env.get("VERCEL"))
        self.var = Path(env.get("EVIDRANT_VAR", Path(tempfile.gettempdir()) / "evidrant" if self.vercel else ROOT / "var"))
        self.ai_on = env.get("EVIDRANT_AI", "auto") != "off" and bool(env.get("OPENAI_API_KEY"))
        self.run_usd = float(env.get("EVIDRANT_RUN_USD", "0.15"))
        self.day_usd = float(env.get("EVIDRANT_DAY_USD", "0.50"))
        self.total_usd = float(env.get("EVIDRANT_TOTAL_USD", "2"))
        self.code = env.get("EVIDRANT_AI_CODE", "")     # When set, only visitors holding the code can use paid AI.
        if self.vercel and not self.code and env.get("EVIDRANT_PUBLIC_AI") != "1":
            self.ai_on = False      # Counters there do not survive a restart, so opening paid AI to everyone must be a clear choice.
        self.per_hour = int(env.get("EVIDRANT_RUNS_PER_HOUR", "120"))
        self.ai_per_hour = int(env.get("EVIDRANT_AI_RUNS_PER_HOUR", "5"))
        self.proxy = env.get("EVIDRANT_TRUST_PROXY") == "1"
        self.salt = env.get("EVIDRANT_SALT", uuid.uuid4().hex)


class Guard:
    """Spending and visit limits. Holds no customer data."""
    def __init__(self, cfg: Settings):
        self.cfg, self.store = cfg, Store(cfg.var / "limits.db")
        self.lock, self.paid = threading.Lock(), 0

    def ai_allowed(self) -> bool:
        """Reserve a full run's limit for every AI run in progress, so runs side by side cannot pass a cap."""
        need = (self.paid + 1) * self.cfg.run_usd
        return self.cfg.ai_on and self.store.spent_today() + need <= self.cfg.day_usd and self.store.spent_ever() + need <= self.cfg.total_usd

    def take(self) -> bool:
        with self.lock:
            ok = self.ai_allowed()
            self.paid += ok
            return ok

    def give_back(self) -> None:
        with self.lock:
            self.paid -= 1


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Columns(Strict):
    date: str
    date_format: str
    amount: str
    count: str | None = None
    fee: str | None = None
    groups: list[str] = Field(default_factory=list, max_length=3)
    factors: list[str] = Field(default_factory=list, max_length=5)


class Past(Strict):
    seq: int
    at: float
    type: Literal["started", "assigned", "found", "agent_failed", "judged", "round_done"]
    data: dict[str, Any]
    text: str = ""


class Spec(Strict):
    source: Literal["practice", "taxi", "file", "blind"]
    columns: Columns | None = None
    a: tuple[date, date] | None = None
    b: tuple[date, date] | None = None
    ai: bool = False
    hide: list[blind.Hidden] | None = Field(None, max_length=3)       # Blind test only. Left out: the server picks and seals.
    log: list[Past] = Field(default_factory=list, max_length=200)     # Steps the browser already has.


def _parse(kind, text: str):
    try:
        return kind.model_validate_json(text)
    except ValidationError:
        raise HTTPException(422, "That request was not complete. Please go back and try again.") from None


@contextmanager
def _on_disk(file: UploadFile | None) -> Iterator[Path]:
    """The upload as a temporary file that is gone when the block ends. Browsers may send it compressed."""
    if file is None:
        raise HTTPException(422, "Please add your file again.")
    with tempfile.TemporaryDirectory(prefix="evidrant-") as d:
        path, head = Path(d) / "data.csv", file.file.read(2)
        file.file.seek(0)
        try:
            src, n = gzip.GzipFile(fileobj=file.file, mode="rb") if head == b"\x1f\x8b" else file.file, 0
            with open(path, "wb") as out:
                while chunk := src.read(1 << 20):
                    n += len(chunk)
                    if n > intake.MAX_BYTES:
                        raise HTTPException(413, f"Files can be up to {intake.MAX_BYTES // 1024 // 1024} MB.")
                    out.write(chunk)
        except (OSError, EOFError):
            raise HTTPException(422, "This file did not arrive in one piece. Please try again.") from None
        yield path


def _dataset(path: Path, c: Columns):
    return intake.build(path, date_col=c.date, date_format=c.date_format, amount=c.amount, count=c.count, fee=c.fee, groups=c.groups, factors=c.factors)


def create_app(cfg: Settings | None = None, team=None) -> FastAPI:
    cfg = cfg or Settings()
    guard, paid_team = Guard(cfg), [team]
    app = FastAPI(title="Evidrant", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.guard = guard

    @app.middleware("http")
    async def shield(req: Request, call_next):
        size = req.headers.get("content-length")
        if req.method == "POST" and (size is None or not size.isdigit() or int(size) > intake.MAX_BYTES + 500_000):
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
        name = "x-vercel-forwarded-for" if cfg.vercel else "cf-connecting-ip" if cfg.proxy else None
        ip = (req.headers.get(name) if name else None) or (req.client.host if req.client else "")
        if not guard.store.allow_visit(kind + hashlib.sha256((cfg.salt + ip).encode()).hexdigest(), n):
            raise HTTPException(429, "You have reached the hourly limit. Please try again later, or open a saved investigation.")

    def may_use_ai(req: Request) -> bool:
        return not cfg.code or hmac.compare_digest(req.headers.get("x-ai-code", "").encode(), cfg.code.encode())

    @app.get("/api/status")
    def status(req: Request):
        return {"ok": True, "ai": may_use_ai(req) and guard.ai_allowed(), "ai_configured": cfg.ai_on, "ai_needs_link": not may_use_ai(req),
                "max_mb": intake.MAX_BYTES // 1024 // 1024, "max_sent_mb": 4 if cfg.vercel else intake.MAX_BYTES // 1024 // 1024}

    @app.post("/api/inspect")
    def inspect(req: Request, file: UploadFile = File()):
        limit(req, "up", 60)
        with _on_disk(file) as p:
            return intake.inspect(p)

    @app.post("/api/sheet")
    def from_sheet(req: Request, link: str = Form(max_length=2000)):
        """The latest rows of a shared Google Sheet, handed straight to the browser. Nothing is kept."""
        limit(req, "up", 60)
        return Response(sheet.fetch(link), media_type="text/csv")

    @app.post("/api/columns")
    def columns(req: Request, file: UploadFile = File(), columns: str = Form()):
        limit(req, "up", 60)
        with _on_disk(file) as p:
            ds, info = _dataset(p, _parse(Columns, columns))
        return {**info, "periods": intake.suggest_periods(ds), "days": int(ds.rows["date"].nunique())}

    @app.post("/api/runs")
    def start(req: Request, spec: str = Form(), file: UploadFile | None = File(None)):
        """Answers with one JSON object per line: the setup, then each step as it happens, then the finished report."""
        s = _parse(Spec, spec)
        limit(req, "run", cfg.per_hour)
        recipe = None
        if s.source == "blind":
            # Each blind test is a new shop, so a dropped connection starts a new one instead of carrying on.
            if s.log:
                raise HTTPException(422, "A blind test cannot be continued. Please start a new one.")
            try:
                recipe = blind.new(s.hide)
            except ValueError:
                raise HTTPException(422, "Choose up to three different changes to hide.") from None
            ds, a, b = blind.build(recipe), A, B
        elif s.source == "file":
            if not (s.columns and s.a and s.b):
                raise HTTPException(422, "Choose both periods.")
            with _on_disk(file) as p:
                ds, a, b = _dataset(p, s.columns)[0], None, None
        else:
            ds, a, b = example(s.source)
        try:
            a, b = Period(*s.a) if s.a else a, Period(*s.b) if s.b else b
            if max(len(a.days), len(b.days)) > 400:
                raise ValueError("Each period can be up to 400 days long.")
            cmp = Comparison(ds, a, b)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        store, past = Store(), [e.model_dump(exclude={"text"}) for e in s.log]
        try:
            if past:
                store.restore("run", past)
                fold(store.events("run")), report(cmp, store.events("run"))
        except (KeyError, TypeError, ValueError, AttributeError):
            raise HTTPException(422, "The saved steps could not be read. Please start again.") from None
        wants = s.ai and may_use_ai(req)
        if wants:
            limit(req, "ai", cfg.ai_per_hour)
        paid = wants and guard.take()

        def work() -> Iterator[str]:
            line = lambda **k: json.dumps(k, default=str) + "\n"
            t = time.perf_counter()
            try:
                yield line(config={"source": s.source, "name": ds.name, "note": ds.note, "ai": paid, "a": [str(a.start), str(a.end)], "b": [str(b.start), str(b.end)],
                                   **({"seal": recipe.seal()} if recipe else {})})
                if paid and paid_team[0] is None:
                    from .agents.model import ModelTeam
                    paid_team[0] = ModelTeam()
                engine = Engine(store, cmp, paid_team[0] if paid else RuleTeam(), max_usd=cfg.run_usd)
                for e in engine.steps("run"):
                    usd = (e["data"].get("usage") or {}).get("usd", 0)
                    if usd:
                        guard.store.add_spend("run", usd)
                    yield line(event={**e, "text": words.sentence(e)})
                done = store.events("run")
                rep = report(cmp, done)
                yield line(report={**rep, "headline": words.headline(rep), "blind_spots": blind_spots(cmp, fold(done)[0].accepted)}, variants=variants(cmp, done), ms=round(1000 * (time.perf_counter() - t)),
                           **({"blind": blind.score(recipe, rep)} if recipe else {}))
            except Exception:
                log.exception("run failed")
                yield line(error="Something went wrong with this investigation. Please start it again.")
            finally:
                if paid:
                    guard.give_back()
        return StreamingResponse(work(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})

    @app.post("/api/blind/rows")
    def blind_rows(req: Request, recipe: str = Form(max_length=2000)):
        """The rows the agents were given, made again from an opened envelope."""
        limit(req, "up", 60)
        return PlainTextResponse(blind.csv(_parse(blind.Recipe, recipe)), media_type="text/csv")

    dist = next((d for d in (ROOT / "web" / "dist", ROOT / "public") if d.exists()), ROOT / "public")
    files = {p.relative_to(dist).as_posix(): p for p in dist.rglob("*") if p.is_file()} if dist.exists() else {}

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        """Local and Docker use. On Vercel these files are served by its network, not by Python."""
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        for name in (path or "index.html", f"{path}.html"):
            if name in files:
                fresh = "no-cache" if name.endswith((".html", ".json")) else "public, max-age=31536000, immutable" if name.startswith("assets/") else "public, max-age=3600"
                return FileResponse(files[name], headers={"Cache-Control": fresh})
        if "404.html" in files:
            return FileResponse(files["404.html"], 404)
        if cfg.vercel:
            return PlainTextResponse("We could not find that page.", 404)
        return PlainTextResponse("The web app has not been built. Run: npm --prefix web run build", 503)

    return app

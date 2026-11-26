"""
Production AI Agent — Day 14 (Lab 06 Complete)

  ✅ Config từ environment (12-factor)        ✅ Structured JSON logging
  ✅ API Key authentication  (auth.py)        ✅ Rate limiting 10 req/min (rate_limiter.py, Redis)
  ✅ Cost guard $10/tháng/user (cost_guard.py, Redis)
  ✅ Health (/health) + Readiness (/ready)    ✅ Graceful shutdown (SIGTERM)
  ✅ Stateless: history/rate-limit/cost đều ở Redis, scale ngang tuỳ ý
"""
import json
import logging
import os
import socket
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import cost_guard, rate_limiter
from app.auth import verify_api_key
from app.config import settings
from app.store import get_redis, redis_ok
from utils.mock_llm import ask as llm_ask


# ── Logging: mỗi dòng là 1 JSON object hợp lệ ─────────────
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = record.getMessage()
        try:
            payload = json.loads(msg)
            if not isinstance(payload, dict):
                raise ValueError
        except ValueError:
            payload = {"msg": msg}
        return json.dumps({
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "lvl": record.levelname,
            **payload,
        }, ensure_ascii=False)


_handler = logging.StreamHandler()
_handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.DEBUG if settings.debug else getattr(logging, settings.log_level, logging.INFO), handlers=[_handler], force=True)
logger = logging.getLogger("agent")


def log(event: str, **fields):
    logger.info(json.dumps({"event": event, **fields}, ensure_ascii=False))


INSTANCE_ID = os.getenv("INSTANCE_ID", socket.gethostname())
START_TIME = time.time()
_is_ready = False
_in_flight = 0
_request_count = 0
HISTORY_MAX = 20
HISTORY_TTL = 3600


# ── Lifespan: startup / graceful shutdown ─────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _is_ready
    log("startup", app=settings.app_name, version=settings.app_version,
        environment=settings.environment, instance=INSTANCE_ID,
        storage="redis" if settings.redis_url else "in-memory (dev only)")
    # Sẵn sàng khi Redis (nếu có cấu hình) trả lời được
    deadline = time.time() + 10
    while settings.redis_url and not redis_ok() and time.time() < deadline:
        time.sleep(0.5)
    _is_ready = (not settings.redis_url) or redis_ok()
    log("ready", ready=_is_ready)

    yield

    # SIGTERM → uvicorn ngừng nhận kết nối mới và chờ request in-flight
    # (timeout_graceful_shutdown) xong rồi mới chạy tới đây.
    _is_ready = False
    log("shutdown", in_flight_remaining=_in_flight, uptime_s=round(time.time() - START_TIME, 1))


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def request_middleware(request: Request, call_next):
    global _in_flight, _request_count
    start = time.time()
    _in_flight += 1
    _request_count += 1
    try:
        response: Response = await call_next(request)
    finally:
        _in_flight -= 1
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Served-By"] = INSTANCE_ID
    if request.url.path not in ("/health", "/ready"):
        log("request", method=request.method, path=request.url.path,
            status=response.status_code, ms=round((time.time() - start) * 1000, 1))
    return response


@app.exception_handler(redis.RedisError)
async def redis_error_handler(request: Request, exc: redis.RedisError):
    log("redis_error", error=type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "State store unavailable"})


# ── Models ────────────────────────────────────────────────
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    user_id: str = Field("anonymous", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:@-]+$")


class AskResponse(BaseModel):
    user_id: str
    question: str
    answer: str
    model: str
    turn: int
    served_by: str
    cost_usd: float
    month_spent_usd: float
    rate_limit_remaining: int
    timestamp: str


# ── Stateless history (Redis list) ────────────────────────
_mem_history: dict[str, list] = {}  # chỉ dùng cho dev không có Redis


def append_history(user_id: str, role: str, content: str) -> int:
    item = json.dumps({"role": role, "content": content,
                       "ts": datetime.now(timezone.utc).isoformat(), "by": INSTANCE_ID}, ensure_ascii=False)
    r = get_redis()
    if r is None:
        h = _mem_history.setdefault(user_id, [])
        h.append(item)
        del h[:-HISTORY_MAX]
        return len(h)
    key = f"hist:{user_id}"
    pipe = r.pipeline()
    pipe.rpush(key, item)
    pipe.ltrim(key, -HISTORY_MAX, -1)
    pipe.expire(key, HISTORY_TTL)
    pipe.llen(key)
    return pipe.execute()[-1]


def load_history(user_id: str) -> list[dict]:
    r = get_redis()
    raw = _mem_history.get(user_id, []) if r is None else r.lrange(f"hist:{user_id}", 0, -1)
    return [json.loads(x) for x in raw]


# ── Endpoints ─────────────────────────────────────────────
@app.get("/", tags=["Info"])
def root():
    return {"app": settings.app_name, "version": settings.app_version, "environment": settings.environment,
            "endpoints": {"ask": "POST /ask (X-API-Key)", "history": "GET /history/{user_id} (X-API-Key)",
                          "health": "GET /health", "ready": "GET /ready"}}


@app.post("/ask", response_model=AskResponse, tags=["Agent"])
async def ask_agent(body: AskRequest, _key: str = Depends(verify_api_key)):
    """Thứ tự guard: auth (401) → rate limit (429) → cost guard (402) → LLM."""
    remaining = rate_limiter.check_rate_limit(body.user_id)
    cost_guard.check_budget(body.user_id)

    turn = append_history(body.user_id, "user", body.question)
    answer = await run_in_threadpool(llm_ask, body.question)
    append_history(body.user_id, "assistant", answer)

    in_tok = max(1, len(body.question.split()) * 2)
    out_tok = max(1, len(answer.split()) * 2)
    cost = cost_guard.record_cost(body.user_id, in_tok, out_tok)

    log("agent_call", user_id=body.user_id, q_len=len(body.question), cost_usd=round(cost, 8))
    return AskResponse(
        user_id=body.user_id, question=body.question, answer=answer, model=settings.llm_model,
        turn=(turn + 1) // 2, served_by=INSTANCE_ID, cost_usd=round(cost, 8),
        month_spent_usd=round(cost_guard.get_spent(body.user_id), 8),
        rate_limit_remaining=remaining, timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/history/{user_id}", tags=["Agent"])
def history(user_id: str, _key: str = Depends(verify_api_key)):
    msgs = load_history(user_id)
    return {"user_id": user_id, "count": len(msgs), "messages": msgs, "served_by": INSTANCE_ID}


@app.get("/health", tags=["Operations"])
def health():
    """Liveness: process còn sống. KHÔNG phụ thuộc Redis để tránh restart oan."""
    return {"status": "ok", "version": settings.app_version, "instance": INSTANCE_ID,
            "uptime_seconds": round(time.time() - START_TIME, 1), "total_requests": _request_count,
            "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/ready", tags=["Operations"])
def ready():
    """Readiness: có nhận traffic được không (đã khởi động xong + Redis sống)."""
    if not _is_ready:
        raise HTTPException(503, "Not ready")
    if settings.redis_url and not redis_ok():
        raise HTTPException(503, "Redis unavailable")
    return {"ready": True, "instance": INSTANCE_ID, "in_flight": _in_flight,
            "storage": "redis" if settings.redis_url else "in-memory"}


@app.get("/metrics", tags=["Operations"])
def metrics(_key: str = Depends(verify_api_key)):
    return {"uptime_seconds": round(time.time() - START_TIME, 1), "total_requests": _request_count,
            "in_flight": _in_flight, "monthly_budget_usd": settings.monthly_budget_usd,
            "rate_limit_per_minute": settings.rate_limit_per_minute}


if __name__ == "__main__":
    log("starting", host=settings.host, port=settings.port)
    uvicorn.run("app.main:app", host=settings.host, port=settings.port,
                reload=settings.debug, timeout_graceful_shutdown=30)

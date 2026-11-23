"""Cost guard: mỗi user có budget cố định mỗi tháng (mặc định $10), lưu trong Redis, tự reset đầu tháng."""
import time
from fastapi import HTTPException
from app.config import settings
from app.store import get_redis

_fallback: dict[str, float] = {}  # chỉ dùng khi không có Redis (dev)


def _key(user_id: str) -> str:
    return f"cost:{user_id}:{time.strftime('%Y-%m', time.gmtime())}"  # key đổi theo tháng → reset tự nhiên


def estimate_cost(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens / 1000) * settings.price_input_per_1k + \
           (output_tokens / 1000) * settings.price_output_per_1k


def get_spent(user_id: str) -> float:
    r = get_redis()
    if r is None:
        return _fallback.get(_key(user_id), 0.0)
    return float(r.get(_key(user_id)) or 0.0)


def check_budget(user_id: str) -> None:
    """Chặn TRƯỚC khi gọi LLM nếu đã hết budget tháng → HTTP 402."""
    spent = get_spent(user_id)
    if spent >= settings.monthly_budget_usd:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "Monthly budget exhausted",
                "used_usd": round(spent, 6),
                "budget_usd": settings.monthly_budget_usd,
                "resets": "first day of next month (UTC)",
            },
        )


def record_cost(user_id: str, input_tokens: int, output_tokens: int) -> float:
    """Cộng chi phí thực tế SAU khi gọi LLM. Dùng INCRBYFLOAT nên nguyên tử giữa các instance."""
    cost = estimate_cost(input_tokens, output_tokens)
    r = get_redis()
    if r is None:
        _fallback[_key(user_id)] = _fallback.get(_key(user_id), 0.0) + cost
    else:
        k = _key(user_id)
        r.incrbyfloat(k, cost)
        r.expire(k, 40 * 24 * 3600)
    return cost

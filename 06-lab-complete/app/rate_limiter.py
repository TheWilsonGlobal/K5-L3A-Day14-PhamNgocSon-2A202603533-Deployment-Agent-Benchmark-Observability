"""Sliding-window rate limiter lưu trong Redis (sorted set) → dùng chung cho mọi instance."""
import time
import uuid
from collections import defaultdict, deque
from fastapi import HTTPException
from app.config import settings
from app.store import get_redis

WINDOW_SECONDS = 60
_fallback: dict[str, deque] = defaultdict(deque)  # chỉ dùng khi không có Redis (dev)


def check_rate_limit(user_id: str) -> int:
    """Raise 429 nếu user vượt limit. Trả về số request còn lại trong cửa sổ."""
    limit = settings.rate_limit_per_minute
    now = time.time()
    r = get_redis()
    if r is None:
        window = _fallback[user_id]
        while window and window[0] <= now - WINDOW_SECONDS:
            window.popleft()
        count = len(window)
        if count < limit:
            window.append(now)
    else:
        key = f"rl:{user_id}"
        member = f"{now}:{uuid.uuid4().hex[:8]}"
        pipe = r.pipeline()
        pipe.zremrangebyscore(key, 0, now - WINDOW_SECONDS)
        pipe.zadd(key, {member: now})
        pipe.zcard(key)
        pipe.expire(key, WINDOW_SECONDS * 2)
        _, _, count_after, _ = pipe.execute()
        if count_after > limit:
            r.zrem(key, member)  # request bị từ chối không được tính vào cửa sổ
            count = limit
        else:
            count = count_after - 1
    if count >= limit:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {limit} req/min",
            headers={"Retry-After": str(WINDOW_SECONDS)},
        )
    return limit - count - 1
